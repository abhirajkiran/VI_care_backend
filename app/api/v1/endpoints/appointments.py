import uuid
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import get_optional_current_user_id, resolve_patient_id
from app.models.admin import AuditLog
from app.models.appointment import Appointment
from app.models.doctor import Doctor
from app.models.hospital import Hospital
from app.models.notification import Notification
from app.models.patient import Patient
from app.models.user import User
from app.schemas.appointment import (
    AppointmentCreate,
    AppointmentResponse,
    CancelAppointmentRequest,
    CheckInRequest,
    QueueStatusResponse,
    RescheduleAppointmentRequest,
    UpdateAppointmentStatusRequest,
)
from app.services.token_service import generate_token

router = APIRouter()


@router.get("", response_model=List[AppointmentResponse])
async def get_appointments(
    patientId: Optional[str] = None,
    doctorId: Optional[str] = None,
    hospitalId: Optional[str] = None,
    department: Optional[str] = None,
    status: Optional[str] = None,
    date: Optional[str] = None,
    search: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user_id: Optional[str] = Depends(get_optional_current_user_id),
):
    """Returns visit appointments from PostgreSQL for mobile app and web admin portal."""
    stmt = select(Appointment)

    if patientId:
        resolved_pid = await resolve_patient_id(patientId, db)
        stmt = stmt.where(or_(Appointment.patient_id == patientId, Appointment.patient_id == resolved_pid))
    elif current_user_id:
        user_res = await db.execute(select(User).where(User.id == current_user_id))
        user = user_res.scalar_one_or_none()
        if user and user.role.lower() == "patient" and user.patient_id:
            stmt = stmt.where(Appointment.patient_id == user.patient_id)
        elif not user:
            p_check = await db.execute(select(Patient).where(Patient.id == current_user_id))
            if p_check.scalar_one_or_none():
                stmt = stmt.where(Appointment.patient_id == current_user_id)

    if doctorId and doctorId != "All":
        stmt = stmt.where(Appointment.doctor_id == doctorId)
    if hospitalId and hospitalId != "All":
        stmt = stmt.where(Appointment.hospital_id == hospitalId)
    if department and department != "All":
        stmt = stmt.where(Appointment.department == department)
    if status and status != "All":
        stmt = stmt.where(Appointment.status.ilike(status))
    if date:
        try:
            d_val = datetime.strptime(date.split("T")[0], "%Y-%m-%d").date()
            stmt = stmt.where(Appointment.appointment_date == d_val)
        except Exception:
            pass
    if search:
        q = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            or_(
                Appointment.patient_name.ilike(q),
                Appointment.doctor_name.ilike(q),
                Appointment.notes.ilike(q),
                Appointment.token_number.ilike(q),
            )
        )

    stmt = stmt.order_by(Appointment.appointment_date.desc(), Appointment.created_at.desc())
    result = await db.execute(stmt)
    appts = result.scalars().all()
    return [AppointmentResponse.model_validate(a) for a in appts]


@router.post("", response_model=AppointmentResponse)
async def book_appointment(
    payload: AppointmentCreate,
    db: AsyncSession = Depends(get_db),
    current_user_id: Optional[str] = Depends(get_optional_current_user_id),
):
    """Books doctor appointment in PostgreSQL and issues an atomic daily Token number."""
    search_id = payload.patient_id or current_user_id
    if search_id:
        search_id = await resolve_patient_id(search_id, db)

    patient: Optional[Patient] = None
    if search_id:
        stmt = select(Patient).where(
            or_(
                Patient.id == search_id,
                Patient.uhid == search_id,
            )
        )
        result = await db.execute(stmt)
        patient = result.scalar_one_or_none()

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient record not found. Please register or select a valid patient.",
        )

    patient_id = patient.id
    patient_name = payload.patient_name or patient.name
    appt_date = payload.appointment_date or datetime.now(timezone.utc).date()

    doc_res = await db.execute(select(Doctor).where(Doctor.id == payload.doctor_id))
    doc = doc_res.scalar_one_or_none()
    hosp_res = await db.execute(select(Hospital).where(Hospital.id == payload.hospital_id))
    hosp = hosp_res.scalar_one_or_none()

    doctor_name = payload.doctor_name or (doc.name if doc else "Attending Physician")
    doctor_spec = payload.doctor_specialization or (doc.specialization if doc else "Specialist")
    dept_name = payload.department or (doc.department if doc else "General Medicine")
    hospital_name = payload.hospital_name or (hosp.name if hosp else "ViCare Hospital")
    time_slot = payload.time_slot or "10:00 AM"
    room_num = payload.room_number or (doc.hospital_location if doc else "OPD 101")

    token_str, seq = await generate_token(db, payload.doctor_id, appt_date)
    appt_id = f"APT-{uuid.uuid4().int % 90000 + 10000}"
    patients_ahead = max(0, seq - 1)
    est_wait = patients_ahead * 10 + 10

    appt = Appointment(
        id=appt_id,
        patient_id=patient_id,
        patient_name=patient_name,
        doctor_id=payload.doctor_id,
        doctor_name=doctor_name,
        doctor_specialization=doctor_spec,
        department=dept_name,
        hospital_id=payload.hospital_id,
        hospital_name=hospital_name,
        appointment_date=appt_date,
        time_slot=time_slot,
        status="scheduled",
        token_number=token_str,
        now_serving_token="A-01",
        patients_ahead=patients_ahead,
        estimated_wait_minutes=est_wait,
        room_number=room_num,
        booking_date=datetime.now(timezone.utc).replace(tzinfo=None),
        notes=payload.notes,
    )
    db.add(appt)
    db.add(
        Notification(
            id=f"notif_{uuid.uuid4().hex[:8]}",
            patient_id=patient_id,
            hospital_id=payload.hospital_id,
            title="Appointment Confirmed",
            body=f"Booking confirmed with {doctor_name} at {hospital_name} on {appt_date} ({time_slot}). Token #{token_str}.",
            is_read=False,
            category="appointment",
            priority="Info",
            action_route=appt_id,
            related_id=appt_id,
        )
    )
    db.add(
        AuditLog(
            id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
            hospital_id=payload.hospital_id,
            action="Created",
            module="Appointments",
            record_id=appt_id,
            user_name=patient_name,
            user_role="Patient",
            details=f"Booked consultation with {doctor_name} (Token #{token_str})",
        )
    )
    await db.commit()
    await db.refresh(appt)
    return AppointmentResponse.model_validate(appt)


@router.get("/{appointment_id}", response_model=AppointmentResponse)
async def get_appointment_by_id(appointment_id: str, db: AsyncSession = Depends(get_db)):
    """Returns single appointment by ID."""
    stmt = select(Appointment).where(Appointment.id == appointment_id)
    result = await db.execute(stmt)
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")
    return AppointmentResponse.model_validate(appt)


@router.post("/{appointment_id}/cancel")
@router.patch("/{appointment_id}/cancel")
@router.put("/{appointment_id}/cancel")
async def cancel_appointment(
    appointment_id: str,
    payload: CancelAppointmentRequest,
    db: AsyncSession = Depends(get_db),
):
    """Cancels a scheduled appointment in PostgreSQL."""
    stmt = select(Appointment).where(Appointment.id == appointment_id)
    result = await db.execute(stmt)
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")

    appt.status = "cancelled"
    appt.notes = f"Cancelled: {payload.reason}"
    db.add(
        Notification(
            id=f"notif_{uuid.uuid4().hex[:8]}",
            patient_id=appt.patient_id,
            hospital_id=appt.hospital_id,
            title="Appointment Cancelled",
            body=f"Your appointment with {appt.doctor_name} on {appt.appointment_date} has been cancelled ({payload.reason}).",
            is_read=False,
            category="appointment",
            priority="Warning",
            action_route=appt.id,
            related_id=appt.id,
        )
    )
    await db.commit()
    return {"success": True, "message": "Appointment cancelled successfully"}


@router.patch("/{appointment_id}/reschedule", response_model=AppointmentResponse)
@router.put("/{appointment_id}/reschedule", response_model=AppointmentResponse)
async def reschedule_appointment(
    appointment_id: str,
    payload: RescheduleAppointmentRequest,
    db: AsyncSession = Depends(get_db),
):
    """Reschedules an appointment in PostgreSQL to a new date and time slot."""
    stmt = select(Appointment).where(Appointment.id == appointment_id)
    result = await db.execute(stmt)
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")

    appt.appointment_date = payload.date
    appt.time_slot = payload.time_slot
    appt.status = "scheduled"
    db.add(
        Notification(
            id=f"notif_{uuid.uuid4().hex[:8]}",
            patient_id=appt.patient_id,
            hospital_id=appt.hospital_id,
            title="Appointment Rescheduled",
            body=f"Appointment with {appt.doctor_name} moved to {payload.date} at {payload.time_slot}.",
            is_read=False,
            category="appointment",
            priority="Info",
            action_route=appt.id,
            related_id=appt.id,
        )
    )
    await db.commit()
    await db.refresh(appt)
    return AppointmentResponse.model_validate(appt)


@router.patch("/{appointment_id}/status", response_model=AppointmentResponse)
@router.put("/{appointment_id}/status", response_model=AppointmentResponse)
async def update_appointment_status(
    appointment_id: str,
    payload: UpdateAppointmentStatusRequest,
    db: AsyncSession = Depends(get_db),
):
    """Updates appointment status in PostgreSQL."""
    stmt = select(Appointment).where(Appointment.id == appointment_id)
    result = await db.execute(stmt)
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")

    appt.status = payload.status
    await db.commit()
    await db.refresh(appt)
    return AppointmentResponse.model_validate(appt)


@router.post("/check-in", response_model=AppointmentResponse)
async def check_in(
    payload: CheckInRequest,
    db: AsyncSession = Depends(get_db),
):
    """Checks in patient on arrival and activates queue presence."""
    stmt = select(Appointment).where(Appointment.id == payload.appointment_id)
    result = await db.execute(stmt)
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")

    appt.status = "checkedIn"
    db.add(
        AuditLog(
            id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
            hospital_id=appt.hospital_id,
            action="Status Changed",
            module="Appointments",
            record_id=appt.id,
            user_name=appt.patient_name,
            user_role="Patient",
            details=f"Patient checked in for Token #{appt.token_number}",
        )
    )
    await db.commit()
    await db.refresh(appt)
    return AppointmentResponse.model_validate(appt)


@router.get("/{appointment_id}/queue", response_model=QueueStatusResponse)
async def get_queue_status(appointment_id: str, db: AsyncSession = Depends(get_db)):
    """Returns live queue status from PostgreSQL."""
    stmt = select(Appointment).where(Appointment.id == appointment_id)
    result = await db.execute(stmt)
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")

    return QueueStatusResponse(
        appointment_id=appt.id,
        token_number=appt.token_number,
        now_serving_token=appt.now_serving_token or "A-01",
        patients_ahead=appt.patients_ahead or 0,
        estimated_wait_minutes=appt.estimated_wait_minutes or 0,
    )
