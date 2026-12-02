import uuid
from datetime import date, timedelta
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import get_password_hash
from app.models.admin import AuditLog, Department
from app.models.hospital import Hospital, HospitalService
from app.models.user import User
from app.schemas.hospital import (
    HospitalListResponse,
    HospitalResponse,
    HospitalServiceResponse,
)
from app.services.distance_service import calculate_haversine_distance

router = APIRouter()


@router.get("", response_model=List[HospitalResponse])
async def get_hospitals(db: AsyncSession = Depends(get_db)):
    """Returns all hospitals in the network from PostgreSQL."""
    stmt = select(Hospital).order_by(Hospital.name)
    result = await db.execute(stmt)
    hospitals = result.scalars().all()
    return [HospitalResponse.model_validate(h) for h in hospitals]


@router.get("/active", response_model=HospitalResponse)
async def get_active_hospital(db: AsyncSession = Depends(get_db)):
    """Returns currently active hospital tenant from PostgreSQL."""
    stmt = select(Hospital).where(Hospital.is_active == True).limit(1)
    result = await db.execute(stmt)
    hospital = result.scalar_one_or_none()
    if not hospital:
        stmt = select(Hospital).limit(1)
        result = await db.execute(stmt)
        hospital = result.scalar_one_or_none()
    if not hospital:
        raise HTTPException(status_code=404, detail="No hospital registered yet. Super Admin can create one.")
    return HospitalResponse.model_validate(hospital)


@router.post("/switch/{hospital_id}")
async def switch_active_hospital(hospital_id: str, db: AsyncSession = Depends(get_db)):
    """Switches active hospital session."""
    stmt = select(Hospital).where(Hospital.id == hospital_id)
    result = await db.execute(stmt)
    hospital = result.scalar_one_or_none()
    if not hospital:
        raise HTTPException(status_code=404, detail="Hospital not found")
    return {
        "success": True,
        "activeHospitalId": hospital.id,
        "name": hospital.name,
    }


@router.post("/{hospital_id}/toggle-status")
async def toggle_hospital_status(hospital_id: str, db: AsyncSession = Depends(get_db)):
    """Toggles active/suspended status of a hospital in PostgreSQL."""
    stmt = select(Hospital).where(Hospital.id == hospital_id)
    result = await db.execute(stmt)
    hospital = result.scalar_one_or_none()
    if not hospital:
        raise HTTPException(status_code=404, detail="Hospital not found")
    hospital.is_active = not hospital.is_active
    hospital.status = "Active" if hospital.is_active else "Suspended"
    await db.commit()
    await db.refresh(hospital)
    return {"id": hospital.id, "isActive": hospital.is_active, "status": hospital.status}


@router.post("", response_model=HospitalResponse)
async def create_hospital(
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Super Admin console: Registers a new hospital tenant and optional Admin login in PostgreSQL."""
    hosp_id = payload.get("id") or f"hosp_{uuid.uuid4().hex[:6]}"
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Hospital name is required")

    slug = (payload.get("slug") or name.lower().replace(" ", "-")).strip()
    plan = payload.get("subscriptionPlan") or (payload.get("subscription") or {}).get("plan") or "Growth"
    today = date.today()
    sub_obj = payload.get("subscription") or {
        "plan": plan,
        "status": "Active",
        "startDate": today.isoformat(),
        "validUntil": (today + timedelta(days=365)).isoformat(),
        "maxDoctors": 60 if plan == "Enterprise" else (30 if plan == "Growth" else 10),
        "maxStaff": 200 if plan == "Enterprise" else (80 if plan == "Growth" else 25),
    }

    departments = payload.get("departments") or ["General Medicine", "Cardiology"]
    wh_cfg = payload.get("workingHoursConfig") or {
        "weekdays": "08:00 AM - 08:00 PM",
        "weekends": "09:00 AM - 05:00 PM",
        "emergency": "24/7 Trauma & Emergency",
    }

    hospital = Hospital(
        id=hosp_id,
        slug=slug,
        name=name,
        legal_name=payload.get("legalName") or f"{name} Healthcare",
        tagline=payload.get("tagline") or "",
        address=payload.get("address", ""),
        city=payload.get("city", ""),
        state=payload.get("state", ""),
        country=payload.get("country", "India"),
        pincode=payload.get("pincode", ""),
        latitude=float(payload.get("latitude") or 9.9816),
        longitude=float(payload.get("longitude") or 76.2999),
        phone=payload.get("phone", ""),
        emergency_phone=payload.get("emergencyPhone") or payload.get("emergency_phone") or payload.get("phone", ""),
        email=payload.get("email", ""),
        website=payload.get("website"),
        gstin=payload.get("gstin"),
        pan=payload.get("pan"),
        registration_number=payload.get("registrationNumber"),
        about=payload.get("tagline") or payload.get("about", ""),
        departments=departments,
        branches=[f"{name} Main Branch"],
        branches_config=[
            {
                "id": f"BR-{uuid.uuid4().hex[:4].upper()}",
                "hospitalId": hosp_id,
                "name": f"{name} Main Branch",
                "code": "MAIN-01",
                "address": payload.get("address", ""),
                "city": payload.get("city", ""),
                "state": payload.get("state", ""),
                "pincode": payload.get("pincode", ""),
                "phone": payload.get("phone", ""),
                "emergencyPhone": payload.get("emergencyPhone") or payload.get("phone", ""),
                "isMainBranch": True,
            }
        ],
        working_hours_config=wh_cfg,
        subscription=sub_obj,
        status="Active",
        department_count=len(departments),
        rating=0.0,
        review_count=0,
        is_active=True,
    )
    db.add(hospital)

    # Create department rows in PostgreSQL for each listed specialty
    for d_name in departments:
        db.add(
            Department(
                id=f"dept_{uuid.uuid4().hex[:6]}",
                hospital_id=hosp_id,
                name=d_name,
                code=d_name[:4].upper(),
                description=f"{d_name} department",
            )
        )

    # Create initial Hospital Admin login user if supplied
    admin_email = (payload.get("initialAdminEmail") or "").strip().lower()
    admin_name = (payload.get("initialAdminName") or "Hospital Admin").strip()
    admin_pwd = payload.get("initialAdminPassword") or "Admin@123"
    if admin_email:
        existing_u = (await db.execute(select(User).where(User.email.ilike(admin_email)))).scalar_one_or_none()
        if not existing_u:
            db.add(
                User(
                    id=f"usr_{uuid.uuid4().hex[:8]}",
                    email=admin_email,
                    login_id=admin_email,
                    phone=payload.get("initialAdminPhone"),
                    name=admin_name,
                    password_hash=get_password_hash(admin_pwd),
                    role="Hospital Admin",
                    hospital_id=hosp_id,
                    status="Active",
                )
            )

    db.add(
        AuditLog(
            id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
            hospital_id=hosp_id,
            action="Created",
            module="Hospitals",
            record_id=hosp_id,
            user_name="Super Admin",
            user_role="Super Admin",
            details=f"Onboarded hospital tenant {name}",
        )
    )
    await db.commit()
    await db.refresh(hospital)
    return HospitalResponse.model_validate(hospital)


@router.patch("/{hospital_id}", response_model=HospitalResponse)
async def update_hospital(
    hospital_id: str,
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Updates hospital branch details, working hours, or branding in PostgreSQL."""
    stmt = select(Hospital).where(Hospital.id == hospital_id)
    result = await db.execute(stmt)
    hospital = result.scalar_one_or_none()
    if not hospital:
        raise HTTPException(status_code=404, detail="Hospital not found")

    field_map = {
        "legalName": "legal_name",
        "logoUrl": "logo_url",
        "emergencyPhone": "emergency_phone",
        "registrationNumber": "registration_number",
        "workingHours": "working_hours",
        "workingHoursConfig": "working_hours_config",
        "branchesConfig": "branches_config",
        "isActive": "is_active",
        "isOpenNow": "is_open_now",
    }

    for k, v in payload.items():
        target = field_map.get(k, k)
        if target == "branches" and isinstance(v, list) and v and isinstance(v[0], dict):
            hospital.branches_config = v
            hospital.branches = [b.get("name", "") for b in v if isinstance(b, dict)]
        elif hasattr(hospital, target) and v is not None:
            setattr(hospital, target, v)

    await db.commit()
    await db.refresh(hospital)
    return HospitalResponse.model_validate(hospital)


@router.get("/nearby", response_model=HospitalListResponse)
async def get_nearby_hospitals(
    latitude: Optional[float] = Query(None),
    longitude: Optional[float] = Query(None),
    radiusKm: Optional[int] = Query(None),
    query: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Returns nearby active hospitals from PostgreSQL sorted by distance."""
    stmt = select(Hospital).where(Hospital.is_active == True)
    result = await db.execute(stmt)
    hospitals = result.scalars().all()

    user_lat = latitude if latitude is not None else 9.9816
    user_lon = longitude if longitude is not None else 76.2999

    hospital_list: List[HospitalResponse] = []
    for h in hospitals:
        dist = calculate_haversine_distance(user_lat, user_lon, h.latitude, h.longitude)
        if radiusKm is not None and dist > radiusKm:
            continue

        if query:
            q = query.lower().strip()
            matches_name = q in h.name.lower()
            matches_city = q in h.city.lower()
            matches_addr = q in h.address.lower()
            matches_dept = any(q in d.lower() for d in (h.departments or []))
            if not (matches_name or matches_city or matches_addr or matches_dept):
                continue

        resp = HospitalResponse.model_validate(h)
        resp.distance_km = dist
        hospital_list.append(resp)

    hospital_list.sort(key=lambda x: x.distance_km)
    return HospitalListResponse(hospitals=hospital_list, total=len(hospital_list))


@router.get("/{hospital_id}", response_model=HospitalResponse)
async def get_hospital_by_id(hospital_id: str, db: AsyncSession = Depends(get_db)):
    """Returns detailed hospital information from PostgreSQL."""
    stmt = select(Hospital).where(Hospital.id == hospital_id)
    result = await db.execute(stmt)
    hospital = result.scalar_one_or_none()
    if not hospital:
        raise HTTPException(status_code=404, detail="Hospital not found")
    return HospitalResponse.model_validate(hospital)


@router.get("/{hospital_id}/departments", response_model=List[str])
async def get_hospital_departments(hospital_id: str, db: AsyncSession = Depends(get_db)):
    """Returns active department names for a hospital."""
    stmt = select(Hospital.departments).where(Hospital.id == hospital_id)
    result = await db.execute(stmt)
    depts = result.scalar_one_or_none()
    return depts or []


@router.get("/{hospital_id}/services", response_model=List[HospitalServiceResponse])
async def get_hospital_services(hospital_id: str, db: AsyncSession = Depends(get_db)):
    """Returns medical and diagnostic services for a hospital from PostgreSQL."""
    stmt = select(HospitalService).where(HospitalService.hospital_id == hospital_id)
    result = await db.execute(stmt)
    services = result.scalars().all()
    return [HospitalServiceResponse.model_validate(s) for s in services]


@router.post("/{hospital_id}/services", response_model=HospitalServiceResponse)
async def create_hospital_service(
    hospital_id: str,
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Adds a medical/diagnostic service for a hospital in PostgreSQL."""
    svc = HospitalService(
        id=payload.get("id") or f"svc_{uuid.uuid4().hex[:6]}",
        hospital_id=hospital_id,
        name=payload.get("name", "Medical Service"),
        description=payload.get("description", ""),
        category=payload.get("category", "General"),
        price=float(payload["price"]) if payload.get("price") is not None else None,
        is_available=bool(payload.get("isAvailable", True)),
    )
    db.add(svc)
    await db.commit()
    await db.refresh(svc)
    return HospitalServiceResponse.model_validate(svc)
