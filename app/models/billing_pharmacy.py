from datetime import datetime
from sqlalchemy import JSON, Column, DateTime, Float, Integer, String
from app.core.database import Base
from app.models.base import TimestampMixin


class Invoice(Base, TimestampMixin):
    __tablename__ = "invoices"

    id = Column(String(50), primary_key=True, index=True)
    invoice_number = Column(String(50), unique=True, nullable=False)
    patient_id = Column(String(50), nullable=False, index=True)
    patient_name = Column(String(150), nullable=False)
    date = Column(DateTime, default=datetime.utcnow, nullable=False)
    services = Column(JSON, default=list)
    subtotal = Column(Float, default=0.0)
    insurance_covered = Column(Float, default=0.0)
    paid_amount = Column(Float, default=0.0)
    balance = Column(Float, default=0.0)
    status = Column(String(30), default="pending")
    hospital_id = Column(String(50), nullable=True, index=True)
    hospital_name = Column(String(200), nullable=True)


class Medicine(Base, TimestampMixin):
    __tablename__ = "medicines"

    id = Column(String(50), primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    generic_name = Column(String(150), default="")
    category = Column(String(80), default="General")
    stock_quantity = Column(Integer, default=0)
    unit = Column(String(40), default="Tablets")
    unit_price = Column(Float, default=0.0)
    expiry_date = Column(DateTime, default=datetime.utcnow)
    min_alert_level = Column(Integer, default=20)
