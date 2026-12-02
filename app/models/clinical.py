from datetime import datetime
from sqlalchemy import JSON, Boolean, Column, DateTime, Float, Integer, String, Text
from app.core.database import Base
from app.models.base import TimestampMixin


class MedicalRecord(Base, TimestampMixin):
    __tablename__ = "medical_records"

    id = Column(String(50), primary_key=True, index=True)
    patient_id = Column(String(50), nullable=False, index=True)
    category = Column(String(50), default="consultation")
    title = Column(String(200), nullable=False)
    doctor_name = Column(String(150), nullable=False)
    department = Column(String(100), nullable=False)
    date = Column(DateTime, default=datetime.utcnow, nullable=False)
    summary = Column(Text, default="")
    findings = Column(JSON, default=list)
    attachment_url = Column(String(500), nullable=True)
    file_type = Column(String(30), default="PDF")


class Prescription(Base, TimestampMixin):
    __tablename__ = "prescriptions"

    id = Column(String(50), primary_key=True, index=True)
    patient_id = Column(String(50), nullable=False, index=True)
    patient_name = Column(String(150), nullable=False)
    patient_uhid = Column(String(50), nullable=True)
    doctor_id = Column(String(50), nullable=False)
    doctor_name = Column(String(150), nullable=False)
    department = Column(String(100), nullable=False)
    date = Column(DateTime, default=datetime.utcnow, nullable=False)
    items = Column(JSON, default=list)
    notes = Column(Text, default="")
    is_dispensed = Column(Boolean, default=False)
    hospital_id = Column(String(50), nullable=True)
    hospital_name = Column(String(200), nullable=True)


class LabTestCatalog(Base, TimestampMixin):
    __tablename__ = "lab_test_catalog"

    id = Column(String(50), primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    code = Column(String(30), nullable=False)
    category = Column(String(80), nullable=False)
    price = Column(Float, default=0.0)
    tat_hours = Column(Integer, default=24)
    is_fasting_required = Column(Boolean, default=False)
    normal_range = Column(String(200), default="")


class LabOrder(Base, TimestampMixin):
    __tablename__ = "lab_orders"

    id = Column(String(50), primary_key=True, index=True)
    patient_id = Column(String(50), nullable=False, index=True)
    patient_name = Column(String(150), nullable=False)
    patient_uhid = Column(String(50), nullable=True)
    doctor_id = Column(String(50), nullable=True)
    doctor_name = Column(String(150), nullable=False)
    department = Column(String(100), default="Diagnostics Lab")
    test_name = Column(String(150), nullable=False)
    date = Column(DateTime, default=datetime.utcnow, nullable=False)
    status = Column(String(30), default="Ordered")
    results = Column(JSON, default=list)
    remarks = Column(Text, nullable=True)
    technician_remarks = Column(Text, nullable=True)


class Vital(Base, TimestampMixin):
    __tablename__ = "vitals"

    id = Column(String(50), primary_key=True, index=True)
    patient_id = Column(String(50), nullable=False, index=True)
    recorded_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    blood_pressure = Column(String(30), default="120/80")
    heart_rate = Column(Integer, default=72)
    temperature = Column(Float, default=98.6)
    spo2 = Column(Integer, default=98)
    respiratory_rate = Column(Integer, default=16)
    weight = Column(Float, default=70.0)
    height = Column(Float, default=175.0)
    recorded_by = Column(String(100), default="Staff Nurse")
