import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import get_password_hash
from app.models.admin import AuditLog
from app.models.appointment import Appointment
from app.models.doctor import Doctor
from app.models.hospital import Hospital
from app.models.user import User
from app.schemas.doctor import DoctorResponse, DoctorSlotsResponse

router = APIRouter()


@router.get("", response_model=List[DoctorResponse])
async def get_doctors(
    hospitalId: Optional[str] = Query(None),
    department: Optional[str] = Query(None),
    query: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Filters doctors by hospital, department, or keyword search from PostgreSQL."""
    stmt = select(Doctor, Hospital.name.label("hosp_name")).join(
        Hospital, Doctor.hospital_id == Hospital.id
    )

    if hospitalId and hospitalId != "ALL":
        stmt = stmt.where(Doctor.hospital_id == hospitalId)

    if department and department != "All":
        stmt = stmt.where(Doctor.department.ilike(department))

    if query:
        q = f"%{query.strip()}%"
        stmt = stmt.where(
            (Doctor.name.ilike(q))
            | (Doctor.specialization.ilike(q))
            | (Doctor.department.ilike(q))
        )

    result = await db.execute(stmt)
    rows = result.all()

    doctor_list: List[DoctorResponse] = []
    for doc, hosp_name in rows:
        resp = DoctorResponse.model_validate(doc)
        resp.hospital_name = hosp_name
        doctor_list.append(resp)

    return doctor_list


@router.post("", response_model=DoctorResponse)
async def create_doctor(
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Registers a new doctor in PostgreSQL (and optional Doctor login account)."""
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Doctor name is required")

    hosp_id = payload.get("hospitalId") or payload.get("hospital_id")
    if not hosp_id:
        first_hosp = (await db.execute(select(Hospital).limit(1))).scalar_one_or_none()
        if not first_hosp:
            raise HTTPException(status_code=400, detail="Create a hospital before adding doctors")
        hosp_id = first_hosp.id
        hosp_name = first_hosp.name
    else:
        hosp = (await db.execute(select(Hospital).where(Hospital.id == hosp_id))).scalar_one_or_none()
        if not hosp:
            raise HTTPException(status_code=404, detail="Hospital not found")
        hosp_name = hosp.name

    doc_id = payload.get("id") or f"doc_{uuid.uuid4().hex[:6]}"
    days = payload.get("days") or payload.get("availableDays") or ["Mon", "Tue", "Wed", "Thu", "Fri"]
    hours = payload.get("hours") or payload.get("availableSchedule") or "09:00 AM - 01:00 PM"
    sched = f"{', '.join(days)} ({hours})" if "(" not in str(hours) else str(hours)
    email = (payload.get("email") or "").strip().lower()

    doctor = Doctor(
        id=doc_id,
        hospital_id=hosp_id,
        name=name,
        specialization=payload.get("specialization", "Specialist"),
        qualifications=payload.get("qualification") or payload.get("qualifications") or "MBBS, MD",
        experience_years=int(payload.get("experienceYears", 5)),
        department=payload.get("department", "General Medicine"),
        languages=payload.get("languages", ["English"]),
        consultation_fee=float(payload.get("consultationFee", 500.0)),
        hospital_location=payload.get("hospitalLocation") or payload.get("room") or "OPD Room 101",
        available_schedule=sched,
        available_days=days,
        email=email or None,
        phone=payload.get("phone"),
        is_available_today=True,
        is_active=True,
    )
    db.add(doctor)

    # Optionally create login credentials for the doctor if email + password supplied
    if email and payload.get("password"):
        existing_u = (await db.execute(select(User).where(User.email.ilike(email)))).scalar_one_or_none()
        if not existing_u:
            db.add(
                User(
                    id=f"usr_{uuid.uuid4().hex[:8]}",
                    email=email,
                    login_id=email,
                    phone=payload.get("phone"),
                    name=name,
                    password_hash=get_password_hash(payload["password"]),
                    role="Doctor",
                    hospital_id=hosp_id,
                    department=doctor.department,
                    doctor_id=doc_id,
                    status="Active",
                )
            )

    db.add(
        AuditLog(
            id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
            hospital_id=hosp_id,
            action="Created",
            module="Doctors",
            record_id=doc_id,
            user_name="Hospital Admin",
            user_role="Hospital Admin",
            details=f"Onboarded doctor {name} ({doctor.department})",
        )
    )
    await db.commit()
    await db.refresh(doctor)

    resp = DoctorResponse.model_validate(doctor)
    resp.hospital_name = hosp_name
    return resp


@router.get("/{doctor_id}", response_model=DoctorResponse)
async def get_doctor_by_id(doctor_id: str, db: AsyncSession = Depends(get_db)):
    """Returns single doctor profile and schedule from PostgreSQL."""
    stmt = (
        select(Doctor, Hospital.name.label("hosp_name"))
        .join(Hospital, Doctor.hospital_id == Hospital.id)
        .where(Doctor.id == doctor_id)
    )
    result = await db.execute(stmt)
    row = result.first()
    if not row:
        raise HTTPException(status_code=404, detail="Doctor not found")
    doc, hosp_name = row
    resp = DoctorResponse.model_validate(doc)
    resp.hospital_name = hosp_name
    return resp


@router.get("/{doctor_id}/slots", response_model=DoctorSlotsResponse)
async def get_doctor_slots(
    doctor_id: str,
    date: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """Returns available consultation time slots after checking existing appointments in PostgreSQL."""
    standard_slots = [
        "09:00 AM",
        "09:30 AM",
        "10:00 AM",
        "10:30 AM",
        "11:00 AM",
        "11:30 AM",
        "02:00 PM",
        "02:30 PM",
        "03:00 PM",
        "03:30 PM",
        "04:00 PM",
    ]
    try:
        target_date = datetime.strptime(date.split("T")[0], "%Y-%m-%d").date()
        res = await db.execute(
            select(Appointment.time_slot).where(
                Appointment.doctor_id == doctor_id,
                Appointment.appointment_date == target_date,
                Appointment.status != "cancelled",
            )
        )
        booked = {row[0] for row in res.all() if row[0]}
        available = [s for s in standard_slots if s not in booked]
    except Exception:
        available = standard_slots

    return DoctorSlotsResponse(
        doctor_id=doctor_id,
        date=date,
        slots=available,
    )


@router.post("/{doctor_id}/emergency-leave")
async def apply_emergency_leave(
    doctor_id: str,
    payload: dict,
    db: AsyncSession = Depends(get_db),
):
    """Doctor applies for acute emergency leave persisted in PostgreSQL."""
    stmt = select(Doctor).where(Doctor.id == doctor_id)
    result = await db.execute(stmt)
    doctor = result.scalar_one_or_none()
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor not found")

    reason = payload.get("reason", "Urgent Emergency Surgery / Acute ICU Case")
    doctor.is_available_today = False
    doctor.emergency_leave_reason = reason
    db.add(
        AuditLog(
            id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
            hospital_id=doctor.hospital_id,
            action="Status Changed",
            module="Doctors",
            record_id=doctor.id,
            user_name=doctor.name,
            user_role="Doctor",
            details=f"Emergency Leave activated: {reason}",
        )
    )
    await db.commit()

    return {
        "success": True,
        "message": f"Emergency Leave activated for {doctor.name}. Receptionist desk & queue alerted.",
        "doctorId": doctor.id,
        "availability": "On Emergency Leave",
        "reason": reason,
    }


@router.post("/{doctor_id}/resume-duty")
async def resume_duty(
    doctor_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Doctor resumes OPD consultation duty in PostgreSQL."""
    stmt = select(Doctor).where(Doctor.id == doctor_id)
    result = await db.execute(stmt)
    doctor = result.scalar_one_or_none()
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor not found")

    doctor.is_available_today = True
    doctor.emergency_leave_reason = None
    db.add(
        AuditLog(
            id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
            hospital_id=doctor.hospital_id,
            action="Status Changed",
            module="Doctors",
            record_id=doctor.id,
            user_name=doctor.name,
            user_role="Doctor",
            details=f"{doctor.name} resumed OPD consultation duty",
        )
    )
    await db.commit()

    return {
        "success": True,
        "message": f"Welcome back {doctor.name}! Duty resumed and OPD room marked available.",
        "doctorId": doctor.id,
        "availability": "Available",
    }
