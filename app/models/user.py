from sqlalchemy import Column, DateTime, String
from app.core.database import Base
from app.models.base import TimestampMixin


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id = Column(String(50), primary_key=True, index=True)
    email = Column(String(150), unique=True, index=True, nullable=True)
    login_id = Column(String(100), unique=True, index=True, nullable=True)
    phone = Column(String(30), index=True, nullable=True)
    name = Column(String(150), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), nullable=False, index=True)  # Super Admin, Hospital Admin, Doctor, Receptionist, patient
    hospital_id = Column(String(50), nullable=True, index=True)
    department = Column(String(100), nullable=True)
    doctor_id = Column(String(50), nullable=True)
    patient_id = Column(String(50), nullable=True)
    status = Column(String(20), default="Active", nullable=False)
    last_login = Column(DateTime, nullable=True)
