import uuid
from datetime import date, datetime
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    create_refresh_token,
    get_current_user_id,
    get_password_hash,
    verify_password,
)
from app.models.admin import AuditLog
from app.models.patient import Patient
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshTokenRequest,
    SendOtpRequest,
    SendOtpResponse,
    TokenResponse,
    VerifyOtpRequest,
)
from app.services.auth_service import send_sms_otp, verify_sms_otp

router = APIRouter()


def _build_user_response(user: User, patient: Optional[Patient] = None) -> Dict[str, Any]:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email or "",
        "loginId": user.login_id or user.email or user.phone or user.id,
        "phone": user.phone or "",
        "role": user.role,
        "hospitalId": user.hospital_id,
        "department": user.department,
        "doctorId": user.doctor_id,
        "patientId": user.patient_id or (patient.id if patient else None),
        "uhid": patient.uhid if patient else "",
        "avatarUrl": patient.avatar_url if patient else None,
        "bloodGroup": patient.blood_group if patient else None,
        "gender": patient.gender if patient else None,
        "status": user.status,
    }


async def _log_audit(
    db: AsyncSession,
    action: str,
    module: str,
    record_id: str,
    user_name: str,
    user_role: str,
    hospital_id: Optional[str],
    details: str,
    ip_address: str = "127.0.0.1",
) -> None:
    try:
        entry = AuditLog(
            id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
            hospital_id=hospital_id,
            timestamp=datetime.utcnow(),
            action=action,
            module=module,
            record_id=record_id,
            ip_address=ip_address,
            user_name=user_name,
            user_role=user_role,
            details=details,
        )
        db.add(entry)
    except Exception:
        pass


@router.post("/send-otp", response_model=SendOtpResponse)
async def send_otp(payload: SendOtpRequest):
    """Generates and dispatches a time-limited OTP to the supplied identifier."""
    phone = payload.phone
    await send_sms_otp(phone)
    return SendOtpResponse(
        success=True,
        message=f"Verification code sent to {phone}",
    )


@router.post("/verify-otp", response_model=TokenResponse)
async def verify_otp(payload: VerifyOtpRequest, db: AsyncSession = Depends(get_db)):
    """Verifies OTP and issues JWT access and refresh tokens for patient users."""
    phone = payload.phone.strip()
    is_valid = await verify_sms_otp(phone, payload.otp)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code.",
        )

    stmt = select(Patient).where(or_(Patient.phone == phone, Patient.email == phone))
    result = await db.execute(stmt)
    patient = result.scalar_one_or_none()
    is_new_user = False

    if not patient:
        is_new_user = True
        patient_id = f"pat_{uuid.uuid4().hex[:8]}"
        uhid = f"PT-{uuid.uuid4().int % 90000 + 10000}"
        patient = Patient(
            id=patient_id,
            uhid=uhid,
            name=(payload.name or "Patient").strip(),
            phone=phone,
            email=phone if "@" in phone else f"{uhid.lower()}@vicare.local",
            date_of_birth=date(1995, 1, 1),
            gender="Not Specified",
            blood_group="Unknown",
        )
        db.add(patient)

    user_res = await db.execute(
        select(User).where(or_(User.patient_id == patient.id, User.phone == phone, User.email == phone))
    )
    user = user_res.scalar_one_or_none()
    if not user:
        user = User(
            id=f"usr_{uuid.uuid4().hex[:8]}",
            email=patient.email,
            login_id=patient.uhid,
            phone=patient.phone,
            name=patient.name,
            password_hash=get_password_hash(uuid.uuid4().hex),
            role="patient",
            patient_id=patient.id,
            status="Active",
        )
        db.add(user)

    await db.commit()
    await db.refresh(patient)
    await db.refresh(user)

    access_token = create_access_token(user.id, extra_claims={"role": user.role, "hospitalId": user.hospital_id})
    refresh_token = create_refresh_token(user.id)

    return TokenResponse(
        token=access_token,
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        is_new_user=is_new_user,
        patient_id=patient.id,
        uhid=patient.uhid,
        user=_build_user_response(user, patient),
    )


@router.post("/register", response_model=TokenResponse)
async def register_user(payload: Dict[str, Any], db: AsyncSession = Depends(get_db)):
    """Registers a new patient account with Login ID/Email and hashed Password in PostgreSQL."""
    name = (payload.get("name") or "").strip()
    email = (payload.get("email") or "").strip().lower()
    login_id = (payload.get("loginId") or payload.get("login_id") or email).strip().lower()
    password = payload.get("password") or ""
    phone = (payload.get("phone") or "").strip()
    role = (payload.get("role") or "patient").strip()

    if not name:
        raise HTTPException(status_code=400, detail="Full name is required.")
    if not email and not login_id:
        raise HTTPException(status_code=400, detail="Email or Login ID is required.")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")

    conditions = []
    if email:
        conditions.append(User.email.ilike(email))
    if login_id:
        conditions.append(User.login_id.ilike(login_id))

    existing_res = await db.execute(select(User).where(or_(*conditions)))
    if existing_res.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="An account with this email or login ID already exists.")

    patient: Optional[Patient] = None
    if role.lower() == "patient":
        patient_id = f"pat_{uuid.uuid4().hex[:8]}"
        uhid = f"PT-{uuid.uuid4().int % 90000 + 10000}"
        unique_phone = phone if phone else f"+91{uuid.uuid4().int % 9000000000 + 1000000000}"
        patient = Patient(
            id=patient_id,
            uhid=uhid,
            name=name,
            phone=unique_phone,
            email=email or f"{uhid.lower()}@vicare.local",
            date_of_birth=date(1995, 1, 1),
            gender="Not Specified",
            blood_group="Unknown",
        )
        db.add(patient)

    user = User(
        id=f"usr_{uuid.uuid4().hex[:8]}",
        email=email or None,
        login_id=login_id or email,
        phone=phone or None,
        name=name,
        password_hash=get_password_hash(password),
        role=role,
        patient_id=patient.id if patient else None,
        hospital_id=payload.get("hospitalId"),
        department=payload.get("department"),
        status="Active",
        last_login=datetime.utcnow(),
    )
    db.add(user)
    await _log_audit(
        db,
        action="Created",
        module="Authentication",
        record_id=user.id,
        user_name=user.name,
        user_role=user.role,
        hospital_id=user.hospital_id,
        details=f"Registered new {user.role} account ({user.email or user.login_id})",
    )
    await db.commit()
    await db.refresh(user)
    if patient:
        await db.refresh(patient)

    access_token = create_access_token(user.id, extra_claims={"role": user.role, "hospitalId": user.hospital_id})
    refresh_token = create_refresh_token(user.id)

    return TokenResponse(
        token=access_token,
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        is_new_user=True,
        patient_id=patient.id if patient else user.id,
        uhid=patient.uhid if patient else "",
        user=_build_user_response(user, patient),
    )


@router.post("/login", response_model=TokenResponse)
async def login_credentials(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Real password-verified login against PostgreSQL users table for all Web & Mobile roles."""
    ident = payload.identifier.strip()
    if not ident or not payload.password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Login ID / Email and password are required.",
        )

    stmt = select(User).where(
        or_(
            User.email.ilike(ident),
            User.login_id.ilike(ident),
            User.phone == ident,
        )
    )
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials. Please verify your email/login ID and password.",
        )

    if user.status == "Disabled":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access Denied: Account for {user.email or user.login_id} is disabled.",
        )

    patient: Optional[Patient] = None
    if user.patient_id:
        p_res = await db.execute(select(Patient).where(Patient.id == user.patient_id))
        patient = p_res.scalar_one_or_none()

    user.last_login = datetime.utcnow()
    client_ip = request.client.host if request.client else "127.0.0.1"
    await _log_audit(
        db,
        action="Login",
        module="Authentication",
        record_id=user.id,
        user_name=user.name,
        user_role=user.role,
        hospital_id=user.hospital_id,
        details=f"{user.role} signed in via credentials",
        ip_address=client_ip,
    )
    await db.commit()

    access_token = create_access_token(
        user.id,
        extra_claims={"role": user.role, "hospitalId": user.hospital_id},
    )
    refresh_token = create_refresh_token(user.id)

    return TokenResponse(
        token=access_token,
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        is_new_user=False,
        patient_id=patient.id if patient else user.id,
        uhid=patient.uhid if patient else "",
        user=_build_user_response(user, patient),
    )


@router.post("/google", response_model=TokenResponse)
async def google_login(payload: Optional[Dict[str, Any]] = None, db: AsyncSession = Depends(get_db)):
    """Google OAuth sign-in against PostgreSQL users/patients."""
    if not payload or not isinstance(payload, dict) or not payload.get("email"):
        raise HTTPException(
            status_code=400,
            detail="Google account email is required for sign in.",
        )

    email = payload["email"].strip().lower()
    name = (payload.get("name") or email.split("@")[0]).strip()

    stmt = select(User).where(User.email.ilike(email))
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()

    is_new = False
    patient: Optional[Patient] = None
    if not user:
        is_new = True
        patient_id = f"pat_{uuid.uuid4().hex[:8]}"
        uhid = f"PT-{uuid.uuid4().int % 90000 + 10000}"
        patient = Patient(
            id=patient_id,
            uhid=uhid,
            name=name,
            email=email,
            phone=f"+91{uuid.uuid4().int % 9000000000 + 1000000000}",
            date_of_birth=date(1995, 1, 1),
            gender="Not Specified",
            blood_group="Unknown",
        )
        db.add(patient)
        user = User(
            id=f"usr_{uuid.uuid4().hex[:8]}",
            email=email,
            login_id=email,
            name=name,
            password_hash=get_password_hash(uuid.uuid4().hex),
            role="patient",
            patient_id=patient.id,
            status="Active",
            last_login=datetime.utcnow(),
        )
        db.add(user)
        await db.commit()
        await db.refresh(patient)
        await db.refresh(user)
    elif user.patient_id:
        p_res = await db.execute(select(Patient).where(Patient.id == user.patient_id))
        patient = p_res.scalar_one_or_none()

    access_token = create_access_token(user.id, extra_claims={"role": user.role, "hospitalId": user.hospital_id})
    refresh_token = create_refresh_token(user.id)

    return TokenResponse(
        token=access_token,
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        is_new_user=is_new,
        patient_id=patient.id if patient else user.id,
        uhid=patient.uhid if patient else "",
        user=_build_user_response(user, patient),
    )


@router.get("/me")
async def get_authenticated_user(
    db: AsyncSession = Depends(get_db),
    current_user_id: str = Depends(get_current_user_id),
):
    """Returns currently authenticated user details from database."""
    res = await db.execute(select(User).where(User.id == current_user_id))
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Authenticated user not found")

    patient: Optional[Patient] = None
    if user.patient_id:
        p_res = await db.execute(select(Patient).where(Patient.id == user.patient_id))
        patient = p_res.scalar_one_or_none()
    return _build_user_response(user, patient)


@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    db: AsyncSession = Depends(get_db),
    current_user_id: str = Depends(get_current_user_id),
):
    """Updates password for the authenticated user."""
    res = await db.execute(select(User).where(User.id == current_user_id))
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if payload.current_password and not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    user.password_hash = get_password_hash(payload.new_password)
    await db.commit()
    return {"success": True, "message": "Password updated successfully"}


@router.post("/forgot-password")
async def forgot_password(payload: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)):
    """Validates email and logs password reset request in audit trail."""
    res = await db.execute(select(User).where(User.email.ilike(payload.email.strip())))
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="No registered account found for that email address.")
    await _log_audit(
        db,
        action="Updated",
        module="Authentication",
        record_id=user.id,
        user_name=user.name,
        user_role=user.role,
        hospital_id=user.hospital_id,
        details=f"Password reset requested for {user.email}",
    )
    await db.commit()
    return {"success": True, "message": f"Password reset verified for {user.email}. Contact Super Admin if locked."}


@router.post("/logout")
async def logout():
    """Logout endpoint."""
    return {"success": True, "message": "Logged out successfully"}


@router.post("/refresh-token")
async def refresh_access_token(payload: RefreshTokenRequest, db: AsyncSession = Depends(get_db)):
    """Issues new access token from refresh token."""
    from jose import JWTError, jwt
    from app.core.config import settings

    try:
        data = jwt.decode(payload.refresh_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if data.get("type") != "refresh":
            raise HTTPException(status_code=400, detail="Invalid token type")
        user_id = data.get("sub")
        res = await db.execute(select(User).where(User.id == user_id))
        user = res.scalar_one_or_none()
        extra = {"role": user.role, "hospitalId": user.hospital_id} if user else None
        new_token = create_access_token(user_id, extra_claims=extra)
        return {
            "token": new_token,
            "access_token": new_token,
            "token_type": "bearer",
        }
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
