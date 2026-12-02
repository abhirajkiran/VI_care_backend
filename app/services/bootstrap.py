from datetime import date
from sqlalchemy import select, text
from app.core.database import AsyncSessionLocal, Base, async_engine
from app.core.security import get_password_hash
from app.models import *  # noqa: F401, F403
from app.models.patient import Patient
from app.models.user import User

DEFAULT_AUTH_ACCOUNTS = [
    {
        "id": "usr_super_admin",
        "email": "superadmin@vicare.com",
        "login_id": "superadmin@vicare.com",
        "phone": "+919000000001",
        "name": "Super Administrator",
        "password": "SuperAdmin@123",
        "role": "Super Admin",
        "hospital_id": None,
        "department": None,
    },
    {
        "id": "usr_hosp_admin",
        "email": "admin@vicare.com",
        "login_id": "admin@vicare.com",
        "phone": "+919000000002",
        "name": "Hospital Administrator",
        "password": "Admin@123",
        "role": "Hospital Admin",
        "hospital_id": None,
        "department": "Administration",
    },
    {
        "id": "usr_doctor",
        "email": "doctor@vicare.com",
        "login_id": "doctor@vicare.com",
        "phone": "+919000000003",
        "name": "Duty Doctor",
        "password": "Doctor@123",
        "role": "Doctor",
        "hospital_id": None,
        "department": "General Medicine",
    },
    {
        "id": "usr_receptionist",
        "email": "reception@vicare.com",
        "login_id": "reception@vicare.com",
        "phone": "+919000000004",
        "name": "Front Desk Receptionist",
        "password": "Reception@123",
        "role": "Receptionist",
        "hospital_id": None,
        "department": "Reception",
    },
]

MOBILE_PATIENT_ACCOUNT = {
    "user_id": "usr_patient_mobile",
    "patient_id": "pat_mobile_01",
    "uhid": "VIC-PAT-01",
    "email": "patient@vicare.com",
    "login_id": "VIC-PAT-01",
    "phone": "+919000000005",
    "name": "Patient User",
    "password": "Patient@123",
}


ALTER_STATEMENTS = [
    "ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS slug VARCHAR(150)",
    "ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS legal_name VARCHAR(200)",
    "ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS tagline VARCHAR(300)",
    "ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS state VARCHAR(100) DEFAULT ''",
    "ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS country VARCHAR(100) DEFAULT 'India'",
    "ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS pincode VARCHAR(20) DEFAULT ''",
    "ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS website VARCHAR(200)",
    "ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS gstin VARCHAR(50)",
    "ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS pan VARCHAR(50)",
    "ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS registration_number VARCHAR(100)",
    "ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS status VARCHAR(30) DEFAULT 'Active'",
    "ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS subscription JSON",
    "ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS branches_config JSON",
    "ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS working_hours_config JSON",
    "ALTER TABLE doctors ADD COLUMN IF NOT EXISTS email VARCHAR(150)",
    "ALTER TABLE doctors ADD COLUMN IF NOT EXISTS phone VARCHAR(50)",
    "ALTER TABLE doctors ADD COLUMN IF NOT EXISTS is_available_today BOOLEAN DEFAULT TRUE",
    "ALTER TABLE doctors ADD COLUMN IF NOT EXISTS emergency_leave_reason VARCHAR(255)",
    "ALTER TABLE patients ADD COLUMN IF NOT EXISTS department VARCHAR(100) DEFAULT 'General Medicine'",
    "ALTER TABLE patients ADD COLUMN IF NOT EXISTS status VARCHAR(30) DEFAULT 'Active'",
    "ALTER TABLE patients ADD COLUMN IF NOT EXISTS city VARCHAR(100) DEFAULT ''",
    "ALTER TABLE patients ADD COLUMN IF NOT EXISTS state VARCHAR(100) DEFAULT ''",
    "ALTER TABLE patients ADD COLUMN IF NOT EXISTS country VARCHAR(100) DEFAULT 'India'",
    "ALTER TABLE patients ADD COLUMN IF NOT EXISTS postal_code VARCHAR(20) DEFAULT ''",
    "ALTER TABLE patients ADD COLUMN IF NOT EXISTS insurance_provider VARCHAR(150)",
    "ALTER TABLE patients ADD COLUMN IF NOT EXISTS policy_number VARCHAR(100)",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS hospital_id VARCHAR(50)",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS priority VARCHAR(20) DEFAULT 'Info'",
    "ALTER TABLE notifications ALTER COLUMN patient_id DROP NOT NULL",
]


async def ensure_schema_and_auth_accounts(clean_demo_data: bool = False) -> None:
    """Creates all PostgreSQL tables, optionally clears old mock rows, and seeds role logins only."""
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for stmt in ALTER_STATEMENTS:
            try:
                await conn.execute(text(stmt))
            except Exception:
                pass

        if clean_demo_data:
            tables_to_clear = [
                "notifications",
                "appointments",
                "family_members",
                "doctor_queue_sessions",
                "medical_records",
                "prescriptions",
                "lab_orders",
                "lab_test_catalog",
                "vitals",
                "invoices",
                "medicines",
                "staff_members",
                "audit_logs",
                "departments",
                "hospital_services",
                "doctors",
                "patients",
                "hospitals",
                "role_permissions",
                "users",
            ]
            for tbl in tables_to_clear:
                try:
                    await conn.execute(text(f"TRUNCATE TABLE {tbl} CASCADE"))
                except Exception:
                    try:
                        await conn.execute(text(f"DELETE FROM {tbl}"))
                    except Exception:
                        pass

    async with AsyncSessionLocal() as db:
        for acc in DEFAULT_AUTH_ACCOUNTS:
            existing = (
                await db.execute(select(User).where(User.email == acc["email"]))
            ).scalar_one_or_none()
            if not existing:
                db.add(
                    User(
                        id=acc["id"],
                        email=acc["email"],
                        login_id=acc["login_id"],
                        phone=acc["phone"],
                        name=acc["name"],
                        password_hash=get_password_hash(acc["password"]),
                        role=acc["role"],
                        hospital_id=acc["hospital_id"],
                        department=acc["department"],
                        status="Active",
                    )
                )

        # Mobile patient account + linked minimal patient profile (so /patients/me works on login)
        pat_user = (
            await db.execute(select(User).where(User.email == MOBILE_PATIENT_ACCOUNT["email"]))
        ).scalar_one_or_none()
        if not pat_user:
            pat = (
                await db.execute(select(Patient).where(Patient.id == MOBILE_PATIENT_ACCOUNT["patient_id"]))
            ).scalar_one_or_none()
            if not pat:
                pat = Patient(
                    id=MOBILE_PATIENT_ACCOUNT["patient_id"],
                    uhid=MOBILE_PATIENT_ACCOUNT["uhid"],
                    name=MOBILE_PATIENT_ACCOUNT["name"],
                    date_of_birth=date(1995, 1, 1),
                    gender="Not Specified",
                    blood_group="Unknown",
                    phone=MOBILE_PATIENT_ACCOUNT["phone"],
                    email=MOBILE_PATIENT_ACCOUNT["email"],
                    address="",
                )
                db.add(pat)

            db.add(
                User(
                    id=MOBILE_PATIENT_ACCOUNT["user_id"],
                    email=MOBILE_PATIENT_ACCOUNT["email"],
                    login_id=MOBILE_PATIENT_ACCOUNT["login_id"],
                    phone=MOBILE_PATIENT_ACCOUNT["phone"],
                    name=MOBILE_PATIENT_ACCOUNT["name"],
                    password_hash=get_password_hash(MOBILE_PATIENT_ACCOUNT["password"]),
                    role="patient",
                    patient_id=MOBILE_PATIENT_ACCOUNT["patient_id"],
                    status="Active",
                )
            )

        await db.commit()
