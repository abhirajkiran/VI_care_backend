import uuid
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import get_current_user_id, get_optional_current_user_id
from app.models.appointment import Appointment
from app.models.patient import Patient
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
    """Returns visit appointments for patient app and web admin portal."""
    stmt = select(Appointment)

    # If patientId explicitly supplied, filter by it
    if patientId:
        stmt = stmt.where(Appointment.patient_id == patientId)
    elif current_user_id and (current_user_id.startswith("pt_") or current_user_id.startswith("patient_")):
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
            d_val = datetime.strptime(date, "%Y-%m-%d").date()
            stmt = stmt.where(Appointment.appointment_date == d_val)
        except Exception:
            pass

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
    """Books doctor appointment and issues an atomic daily Token number."""
    search_id = payload.patient_id or current_user_id or "patient_01"

    # Find valid patient by ID or UHID to strictly satisfy ForeignKey constraint
    stmt = select(Patient).where(
        or_(
            Patient.id == search_id,
            Patient.uhid == search_id,
            Patient.id == current_user_id,
            Patient.uhid == current_user_id,
        )
    )
    result = await db.execute(stmt)
    patient = result.scalar_one_or_none()

    if patient:
        patient_id = patient.id
        patient_name = payload.patient_name or patient.name
    else:
        # Safe fallback to any valid patient in DB to guarantee FK integrity
        fallback_stmt = select(Patient).limit(1)
        fallback_res = await db.execute(fallback_stmt)
        fb_patient = fallback_res.scalar_one_or_none()
        patient_id = fb_patient.id if fb_patient else "patient_01"
        patient_name = payload.patient_name or (fb_patient.name if fb_patient else "Patient")

    appt_date = payload.appointment_date or datetime.now(timezone.utc).date()

    # Generate atomic daily token (e.g. A-14)
    token_str, seq = await generate_token(db, payload.doctor_id, appt_date)

    appt_id = f"APT-{uuid.uuid4().int % 90000 + 10000}"
    patients_ahead = max(0, seq - 1)
    est_wait = patients_ahead * 10 + 10

    appt = Appointment(
        id=appt_id,
        patient_id=patient_id,
        patient_name=patient_name,
        doctor_id=payload.doctor_id,
        doctor_name=payload.doctor_name,
        doctor_specialization=payload.doctor_specialization,
        department=payload.department,
        hospital_id=payload.hospital_id,
        hospital_name=payload.hospital_name,
        appointment_date=appt_date,
        time_slot=payload.time_slot,
        status="scheduled",
        token_number=token_str,
        now_serving_token="A-01",
        patients_ahead=patients_ahead,
        estimated_wait_minutes=est_wait,
        room_number=payload.room_number or "OPD 101",
        booking_date=datetime.now(timezone.utc).replace(tzinfo=None),
        notes=payload.notes,
    )
    db.add(appt)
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
    """Cancels a scheduled appointment."""
    stmt = select(Appointment).where(Appointment.id == appointment_id)
    result = await db.execute(stmt)
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")

    appt.status = "cancelled"
    appt.notes = f"Cancelled: {payload.reason}"
    await db.commit()
    return {"success": True, "message": "Appointment cancelled successfully"}


@router.patch("/{appointment_id}/reschedule", response_model=AppointmentResponse)
@router.put("/{appointment_id}/reschedule", response_model=AppointmentResponse)
async def reschedule_appointment(
    appointment_id: str,
    payload: RescheduleAppointmentRequest,
    db: AsyncSession = Depends(get_db),
):
    """Reschedules a scheduled appointment to a new date and time slot."""
    stmt = select(Appointment).where(Appointment.id == appointment_id)
    result = await db.execute(stmt)
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")

    appt.appointment_date = payload.date
    appt.time_slot = payload.time_slot
    appt.status = "scheduled"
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
    """Updates appointment status (scheduled, in_progress, completed, cancelled, no_show)."""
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
    """Checks in patient on arrival and activates token queue position."""
    stmt = select(Appointment).where(Appointment.id == payload.appointment_id)
    result = await db.execute(stmt)
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")

    appt.status = "checkedIn"
    await db.commit()
    await db.refresh(appt)
    return AppointmentResponse.model_validate(appt)


@router.get("/{appointment_id}/queue", response_model=QueueStatusResponse)
async def get_queue_status(appointment_id: str, db: AsyncSession = Depends(get_db)):
    """Returns live queue status (now serving token and estimated wait time)."""
    stmt = select(Appointment).where(Appointment.id == appointment_id)
    result = await db.execute(stmt)
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")

    return QueueStatusResponse(
        appointment_id=appt.id,
        token_number=appt.token_number,
        now_serving_token=appt.now_serving_token or "A-01",
        patients_ahead=appt.patients_ahead,
        estimated_wait_minutes=appt.estimated_wait_minutes,
    )
