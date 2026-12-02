import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.models.admin import AuditLog, Department, RolePermissionConfig, StaffMember
from app.models.appointment import Appointment
from app.models.billing_pharmacy import Invoice, Medicine
from app.models.clinical import LabOrder
from app.models.doctor import Doctor
from app.models.hospital import Hospital
from app.models.patient import Patient
from app.schemas.staff import AuditLogItem, StaffMemberItem

router = APIRouter()


@router.get("/staff", response_model=List[StaffMemberItem])
async def get_staff_members(
    hospitalId: Optional[str] = Query(None),
    department: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Returns staff roster from PostgreSQL for hospital administration."""
    stmt = select(StaffMember).order_by(StaffMember.created_at.desc())
    if hospitalId:
        stmt = stmt.where(StaffMember.hospital_id == hospitalId)
    if department and department != "All":
        stmt = stmt.where(StaffMember.department.ilike(department))

    result = await db.execute(stmt)
    rows = result.scalars().all()
    return [
        StaffMemberItem(
            id=r.id,
            hospitalId=r.hospital_id or "",
            name=r.name,
            role=r.role,
            department=r.department,
            phone=r.phone,
            email=r.email,
            joiningDate=r.joining_date,
            shift=r.shift,
            status=r.status,
        )
        for r in rows
    ]


@router.post("/staff", response_model=StaffMemberItem)
async def create_staff_member(
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Creates a new hospital staff member in PostgreSQL."""
    staff_id = payload.get("id") or f"EMP-{uuid.uuid4().hex[:6].upper()}"
    member = StaffMember(
        id=staff_id,
        hospital_id=payload.get("hospitalId") or payload.get("hospital_id"),
        name=payload.get("name", "").strip(),
        role=payload.get("role", "Receptionist"),
        department=payload.get("department", "General"),
        phone=payload.get("phone", ""),
        email=payload.get("email", ""),
        joining_date=payload.get("joiningDate") or date.today().isoformat(),
        shift=payload.get("shift", "Morning"),
        status=payload.get("status", "Active"),
    )
    if not member.name:
        raise HTTPException(status_code=400, detail="Staff member name is required")

    db.add(member)
    db.add(
        AuditLog(
            id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
            hospital_id=member.hospital_id,
            timestamp=datetime.utcnow(),
            action="Created",
            module="Staff",
            record_id=member.id,
            user_name="Hospital Admin",
            user_role="Hospital Admin",
            details=f"Added staff member {member.name} ({member.role})",
        )
    )
    await db.commit()
    await db.refresh(member)

    return StaffMemberItem(
        id=member.id,
        hospitalId=member.hospital_id or "",
        name=member.name,
        role=member.role,
        department=member.department,
        phone=member.phone,
        email=member.email,
        joiningDate=member.joining_date,
        shift=member.shift,
        status=member.status,
    )


@router.patch("/staff/{staff_id}/status", response_model=StaffMemberItem)
async def toggle_staff_status(
    staff_id: str,
    payload: Optional[Dict[str, Any]] = None,
    db: AsyncSession = Depends(get_db),
):
    """Toggles or updates staff member Active/Disabled status."""
    res = await db.execute(select(StaffMember).where(StaffMember.id == staff_id))
    member = res.scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=404, detail="Staff member not found")

    if payload and payload.get("status"):
        member.status = payload["status"]
    else:
        member.status = "Disabled" if member.status == "Active" else "Active"

    await db.commit()
    await db.refresh(member)
    return StaffMemberItem(
        id=member.id,
        hospitalId=member.hospital_id or "",
        name=member.name,
        role=member.role,
        department=member.department,
        phone=member.phone,
        email=member.email,
        joiningDate=member.joining_date,
        shift=member.shift,
        status=member.status,
    )


@router.get("/audit-logs", response_model=List[AuditLogItem])
async def get_audit_logs(
    hospitalId: Optional[str] = Query(None),
    module: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Compliance & operational audit logs persisted in PostgreSQL."""
    stmt = select(AuditLog).order_by(AuditLog.timestamp.desc()).limit(200)
    if hospitalId:
        stmt = stmt.where(AuditLog.hospital_id == hospitalId)
    if module and module != "All":
        stmt = stmt.where(AuditLog.module.ilike(module))

    result = await db.execute(stmt)
    logs = result.scalars().all()
    return [
        AuditLogItem(
            id=l.id,
            hospitalId=l.hospital_id or "",
            timestamp=l.timestamp.isoformat() if l.timestamp else datetime.utcnow().isoformat(),
            action=l.action,
            module=l.module,
            recordId=l.record_id,
            ipAddress=l.ip_address or "127.0.0.1",
            userName=l.user_name or "System",
            userRole=l.user_role or "System",
            details=l.details or "",
        )
        for l in logs
    ]


@router.get("/roles/permissions/{role}")
async def get_role_permissions(role: str, db: AsyncSession = Depends(get_db)):
    """Gets persisted RBAC permission matrix for a role."""
    res = await db.execute(select(RolePermissionConfig).where(RolePermissionConfig.role == role))
    cfg = res.scalar_one_or_none()
    return {"role": role, "matrix": cfg.matrix if cfg else None}


@router.put("/roles/permissions/{role}")
async def save_role_permissions(
    role: str,
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Persists RBAC permission matrix for a role into PostgreSQL."""
    matrix = payload.get("matrix", {})
    res = await db.execute(select(RolePermissionConfig).where(RolePermissionConfig.role == role))
    cfg = res.scalar_one_or_none()
    if cfg:
        cfg.matrix = matrix
    else:
        cfg = RolePermissionConfig(role=role, matrix=matrix)
        db.add(cfg)

    db.add(
        AuditLog(
            id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
            timestamp=datetime.utcnow(),
            action="Updated",
            module="RBAC",
            record_id=role,
            user_name="Super Admin",
            user_role="Super Admin",
            details=f"Updated permission matrix for role {role}",
        )
    )
    await db.commit()
    return {"success": True, "role": role, "matrix": matrix}


@router.get("/admin/dashboard-summary")
async def get_dashboard_summary(
    hospitalId: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Returns real PostgreSQL counts and live telemetry for the Web Dashboard and Reports."""
    hosp_count = (await db.execute(select(func.count(Hospital.id)))).scalar() or 0
    pat_count = (await db.execute(select(func.count(Patient.id)))).scalar() or 0

    doc_stmt = select(Doctor)
    appt_stmt = select(Appointment)
    dept_stmt = select(Department)
    inv_stmt = select(Invoice)

    if hospitalId:
        doc_stmt = doc_stmt.where(Doctor.hospital_id == hospitalId)
        appt_stmt = appt_stmt.where(Appointment.hospital_id == hospitalId)
        dept_stmt = dept_stmt.where(Department.hospital_id == hospitalId)
        inv_stmt = inv_stmt.where(Invoice.hospital_id == hospitalId)

    doctors = (await db.execute(doc_stmt)).scalars().all()
    appointments = (await db.execute(appt_stmt)).scalars().all()
    departments = (await db.execute(dept_stmt)).scalars().all()
    invoices = (await db.execute(inv_stmt)).scalars().all()
    medicines_count = (await db.execute(select(func.count(Medicine.id)))).scalar() or 0
    lab_orders_count = (await db.execute(select(func.count(LabOrder.id)))).scalar() or 0

    today = date.today()
    today_appts = [a for a in appointments if a.appointment_date == today]
    waiting_count = sum(1 for a in today_appts if a.status in ("scheduled", "Scheduled", "checkedIn", "Checked-in", "Waiting"))
    in_consult_count = sum(1 for a in today_appts if a.status in ("in_progress", "inProgress", "In Consultation"))
    completed_today = sum(1 for a in today_appts if a.status in ("completed", "Completed"))
    emergency_count = sum(1 for a in today_appts if getattr(a, "is_emergency", False))
    active_doctors = sum(1 for d in doctors if getattr(d, "is_available_today", True))

    total_revenue = sum(float(inv.paid_amount or 0) for inv in invoices)
    pending_balance = sum(float(inv.balance or 0) for inv in invoices)

    return {
        "hospitalsCount": hosp_count,
        "patientsCount": pat_count,
        "doctorsCount": len(doctors),
        "activeDoctorsCount": active_doctors,
        "departmentsCount": len(departments),
        "todayAppointmentsCount": len(today_appts),
        "totalAppointmentsCount": len(appointments),
        "waitingPatientsCount": waiting_count,
        "inConsultationCount": in_consult_count,
        "completedTodayCount": completed_today,
        "emergencyCasesCount": emergency_count,
        "medicinesCount": medicines_count,
        "labOrdersCount": lab_orders_count,
        "totalRevenue": total_revenue,
        "pendingBalance": pending_balance,
    }
