from datetime import datetime
from sqlalchemy import JSON, Boolean, Column, Date, DateTime, Integer, String, Text
from app.core.database import Base
from app.models.base import TimestampMixin


class Department(Base, TimestampMixin):
    __tablename__ = "departments"

    id = Column(String(50), primary_key=True, index=True)
    hospital_id = Column(String(50), nullable=True, index=True)
    name = Column(String(150), nullable=False)
    code = Column(String(30), nullable=False)
    head_doctor = Column(String(150), nullable=True)
    description = Column(Text, nullable=True)
    doctors_count = Column(Integer, default=0)
    staff_count = Column(Integer, default=0)
    active_appointments = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)


class StaffMember(Base, TimestampMixin):
    __tablename__ = "staff_members"

    id = Column(String(50), primary_key=True, index=True)
    hospital_id = Column(String(50), nullable=True, index=True)
    name = Column(String(150), nullable=False)
    role = Column(String(80), nullable=False)
    department = Column(String(100), default="General", nullable=False)
    phone = Column(String(50), default="", nullable=False)
    email = Column(String(150), default="", nullable=False)
    joining_date = Column(String(30), nullable=False)
    shift = Column(String(30), default="Morning", nullable=False)
    status = Column(String(30), default="Active", nullable=False)


class AuditLog(Base, TimestampMixin):
    __tablename__ = "audit_logs"

    id = Column(String(50), primary_key=True, index=True)
    hospital_id = Column(String(50), nullable=True, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    action = Column(String(50), nullable=False)
    module = Column(String(80), nullable=False)
    record_id = Column(String(80), nullable=False)
    ip_address = Column(String(50), default="127.0.0.1")
    user_name = Column(String(150), default="System")
    user_role = Column(String(50), default="System")
    details = Column(Text, default="")


class DoctorQueueSession(Base, TimestampMixin):
    __tablename__ = "doctor_queue_sessions"

    id = Column(String(100), primary_key=True, index=True)  # e.g., "{doctor_id}:{hospital_id}:{date}"
    doctor_id = Column(String(50), nullable=False, index=True)
    hospital_id = Column(String(50), nullable=False, index=True)
    session_date = Column(Date, nullable=False, index=True)
    is_paused = Column(Boolean, default=False)
    pause_reason = Column(String(255), nullable=True)
    delay_minutes = Column(Integer, default=0)
    current_active_token_id = Column(String(50), nullable=True)


class RolePermissionConfig(Base, TimestampMixin):
    __tablename__ = "role_permissions"

    role = Column(String(50), primary_key=True)
    matrix = Column(JSON, nullable=False, default=dict)
