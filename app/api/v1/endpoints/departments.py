import uuid
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.models.admin import AuditLog, Department
from app.models.hospital import Hospital
from app.schemas.department import DepartmentResponse

router = APIRouter()


def _to_response(d: Department) -> DepartmentResponse:
    return DepartmentResponse(
        id=d.id,
        hospitalId=d.hospital_id,
        name=d.name,
        code=d.code,
        headDoctor=d.head_doctor or "",
        doctorsCount=d.doctors_count or 0,
        staffCount=d.staff_count or 0,
        totalBeds=0,
        availableBeds=0,
        activeAppointments=d.active_appointments or 0,
        description=d.description or "",
    )


@router.get("", response_model=List[DepartmentResponse])
async def get_departments(
    hospitalId: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Returns medical departments from PostgreSQL filtered optionally by hospitalId."""
    stmt = select(Department).where(Department.is_active == True).order_by(Department.name)
    if hospitalId:
        stmt = stmt.where(Department.hospital_id == hospitalId)

    result = await db.execute(stmt)
    depts = result.scalars().all()
    return [_to_response(d) for d in depts]


@router.post("", response_model=DepartmentResponse)
async def create_department(
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Creates a new department in PostgreSQL and registers it on the hospital."""
    name = (payload.get("name") or "").strip()
    code = (payload.get("code") or name[:4]).strip().upper()
    if not name:
        raise HTTPException(status_code=400, detail="Department name is required")

    hosp_id = payload.get("hospitalId") or payload.get("hospital_id")
    dept = Department(
        id=payload.get("id") or f"dept_{uuid.uuid4().hex[:8]}",
        hospital_id=hosp_id,
        name=name,
        code=code,
        head_doctor=payload.get("headDoctor") or payload.get("head_doctor") or "",
        description=payload.get("description") or "",
        doctors_count=int(payload.get("doctorsCount") or 0),
        staff_count=int(payload.get("staffCount") or 0),
        active_appointments=int(payload.get("activeAppointments") or 0),
        is_active=True,
    )
    db.add(dept)

    if hosp_id:
        h_res = await db.execute(select(Hospital).where(Hospital.id == hosp_id))
        hosp = h_res.scalar_one_or_none()
        if hosp:
            existing_depts = list(hosp.departments or [])
            if name not in existing_depts:
                existing_depts.append(name)
                hosp.departments = existing_depts
                hosp.department_count = len(existing_depts)

    db.add(
        AuditLog(
            id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
            hospital_id=hosp_id,
            action="Created",
            module="Departments",
            record_id=dept.id,
            user_name="Hospital Admin",
            user_role="Hospital Admin",
            details=f"Created department {dept.name} ({dept.code})",
        )
    )
    await db.commit()
    await db.refresh(dept)
    return _to_response(dept)


@router.delete("/{department_id}")
async def delete_department(
    department_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Deletes a department from PostgreSQL."""
    res = await db.execute(select(Department).where(Department.id == department_id))
    dept = res.scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")
    await db.delete(dept)
    await db.commit()
    return {"success": True, "message": f"Department {department_id} deleted"}


@router.get("/names", response_model=List[str])
async def get_department_names(
    hospitalId: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Returns distinct department names stored in PostgreSQL."""
    stmt = select(Department.name).where(Department.is_active == True).order_by(Department.name)
    if hospitalId:
        stmt = stmt.where(Department.hospital_id == hospitalId)
    res = await db.execute(stmt)
    names = list(dict.fromkeys([r for r in res.scalars().all() if r]))
    return ["All"] + names
