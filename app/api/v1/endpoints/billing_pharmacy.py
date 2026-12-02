import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.models.billing_pharmacy import Invoice, Medicine
from app.models.clinical import Prescription
from app.schemas.billing_pharmacy import (
    BillPaymentRequest,
    BillSchema,
    PharmacyItemSchema,
)

router = APIRouter()


def _invoice_to_schema(inv: Invoice) -> BillSchema:
    return BillSchema(
        id=inv.id,
        invoiceNumber=inv.invoice_number,
        patientId=inv.patient_id,
        patientName=inv.patient_name,
        date=inv.date,
        services=inv.services or [],
        subtotal=float(inv.subtotal or 0),
        insuranceCovered=float(inv.insurance_covered or 0),
        paidAmount=float(inv.paid_amount or 0),
        balance=float(inv.balance or 0),
        status=inv.status,
        hospitalId=inv.hospital_id,
        hospitalName=inv.hospital_name,
    )


def _med_to_schema(m: Medicine) -> PharmacyItemSchema:
    return PharmacyItemSchema(
        id=m.id,
        name=m.name,
        genericName=m.generic_name,
        category=m.category,
        stockQuantity=m.stock_quantity,
        unit=m.unit,
        unitPrice=float(m.unit_price or 0),
        expiryDate=m.expiry_date,
        minAlertLevel=m.min_alert_level,
    )


@router.get("/billing/invoices", response_model=List[BillSchema])
@router.get("/invoices", response_model=List[BillSchema])
async def get_invoices(
    patientId: Optional[str] = Query(None),
    hospitalId: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Returns patient invoices and receipts from PostgreSQL."""
    stmt = select(Invoice).order_by(Invoice.date.desc())
    if patientId:
        stmt = stmt.where(Invoice.patient_id == patientId)
    if hospitalId:
        stmt = stmt.where(Invoice.hospital_id == hospitalId)
    res = await db.execute(stmt)
    return [_invoice_to_schema(inv) for inv in res.scalars().all()]


@router.post("/invoices", response_model=BillSchema)
@router.post("/billing/invoices", response_model=BillSchema, include_in_schema=False)
async def create_invoice(
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Creates a hospital billing invoice in PostgreSQL."""
    inv_id = payload.get("id") or f"INV-{uuid.uuid4().hex[:6].upper()}"
    inv_num = payload.get("invoiceNumber") or inv_id
    subtotal = float(payload.get("subtotal") or payload.get("totalAmount") or 0)
    ins = float(payload.get("insuranceCovered") or 0)
    paid = float(payload.get("paidAmount") or 0)
    balance = max(0.0, subtotal - ins - paid)
    status_val = "paid" if balance <= 0 else ("partiallyPaid" if paid > 0 else "pending")

    inv = Invoice(
        id=inv_id,
        invoice_number=inv_num,
        patient_id=payload.get("patientId", ""),
        patient_name=payload.get("patientName", "Patient"),
        date=datetime.utcnow(),
        services=payload.get("services") or payload.get("items") or [],
        subtotal=subtotal,
        insurance_covered=ins,
        paid_amount=paid,
        balance=balance,
        status=status_val,
        hospital_id=payload.get("hospitalId"),
        hospital_name=payload.get("hospitalName"),
    )
    db.add(inv)
    await db.commit()
    await db.refresh(inv)
    return _invoice_to_schema(inv)


@router.post("/billing/pay")
@router.post("/invoices/{invoice_id}/payment")
async def pay_invoice(
    payload: BillPaymentRequest,
    invoice_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """Processes digital bill payment and updates balance in PostgreSQL."""
    target_id = invoice_id or payload.bill_id
    res = await db.execute(
        select(Invoice).where(or_(Invoice.id == target_id, Invoice.invoice_number == target_id))
    )
    inv = res.scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=404, detail=f"Invoice {target_id} not found")

    if payload.amount <= 0:
        raise HTTPException(status_code=400, detail="Payment amount must be greater than zero")

    inv.paid_amount = float(inv.paid_amount or 0) + float(payload.amount)
    new_balance = max(0.0, float(inv.subtotal or 0) - float(inv.insurance_covered or 0) - inv.paid_amount)
    inv.balance = new_balance
    inv.status = "paid" if new_balance <= 0 else "partiallyPaid"

    await db.commit()
    await db.refresh(inv)
    return _invoice_to_schema(inv)


@router.get("/pharmacy/inventory", response_model=List[PharmacyItemSchema])
@router.get("/medicines", response_model=List[PharmacyItemSchema])
async def get_pharmacy_inventory(
    query: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Returns pharmacy medicine catalog and stock availability from PostgreSQL."""
    stmt = select(Medicine).order_by(Medicine.name)
    if query:
        q = f"%{query.strip().lower()}%"
        stmt = stmt.where(Medicine.name.ilike(q) | Medicine.generic_name.ilike(q))
    res = await db.execute(stmt)
    return [_med_to_schema(m) for m in res.scalars().all()]


@router.post("/medicines", response_model=PharmacyItemSchema)
@router.post("/pharmacy/inventory", response_model=PharmacyItemSchema)
async def create_medicine(item: Dict[str, Any], db: AsyncSession = Depends(get_db)):
    """Adds a new medicine to pharmacy catalog in PostgreSQL."""
    new_id = item.get("id") or f"MED-{uuid.uuid4().hex[:6].upper()}"
    expiry = item.get("expiryDate")
    if isinstance(expiry, str):
        try:
            expiry = datetime.fromisoformat(expiry.replace("Z", ""))
        except Exception:
            expiry = datetime.utcnow() + timedelta(days=365)
    elif not expiry:
        expiry = datetime.utcnow() + timedelta(days=365)

    med = Medicine(
        id=new_id,
        name=item.get("name", "New Medicine"),
        generic_name=item.get("genericName", item.get("name", "")),
        category=item.get("category", "General"),
        stock_quantity=int(item.get("stockQuantity", item.get("quantity", 100))),
        unit=item.get("unit", "Tablets"),
        unit_price=float(item.get("unitPrice", item.get("price", 10.0))),
        expiry_date=expiry,
        min_alert_level=int(item.get("minAlertLevel", 20)),
    )
    db.add(med)
    await db.commit()
    await db.refresh(med)
    return _med_to_schema(med)


@router.patch("/medicines/{medicine_id}/stock", response_model=PharmacyItemSchema)
async def update_medicine_stock(
    medicine_id: str,
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Updates stock quantity for a medicine in PostgreSQL."""
    res = await db.execute(select(Medicine).where(Medicine.id == medicine_id))
    med = res.scalar_one_or_none()
    if not med:
        raise HTTPException(status_code=404, detail=f"Medicine {medicine_id} not found")

    if "quantity" in payload:
        med.stock_quantity = int(payload["quantity"])
    elif "stockQuantity" in payload:
        med.stock_quantity = int(payload["stockQuantity"])

    await db.commit()
    await db.refresh(med)
    return _med_to_schema(med)


@router.post("/pharmacy/dispense")
async def dispense_pharmacy_prescription(
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Marks prescription as dispensed in PostgreSQL."""
    prescription_id = payload.get("prescriptionId") or payload.get("id")
    if not prescription_id:
        raise HTTPException(status_code=400, detail="prescriptionId is required")

    res = await db.execute(select(Prescription).where(Prescription.id == prescription_id))
    rx = res.scalar_one_or_none()
    if not rx:
        raise HTTPException(status_code=404, detail=f"Prescription {prescription_id} not found")

    rx.is_dispensed = True
    await db.commit()
    return {
        "success": True,
        "message": f"Prescription {prescription_id} dispensed successfully",
        "dispensedAt": datetime.utcnow().isoformat(),
        "status": "Dispensed",
    }


@router.get("/pharmacy/prescriptions")
async def get_pharmacy_prescriptions(
    patientId: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Returns pharmacy dispensing queue from PostgreSQL."""
    stmt = select(Prescription).order_by(Prescription.date.desc())
    if patientId:
        stmt = stmt.where(Prescription.patient_id == patientId)
    res = await db.execute(stmt)
    return [
        {
            "id": p.id,
            "patientId": p.patient_id,
            "patientName": p.patient_name,
            "patientUhid": p.patient_uhid,
            "doctorId": p.doctor_id,
            "doctorName": p.doctor_name,
            "department": p.department,
            "date": p.date.isoformat() if p.date else None,
            "items": p.items or [],
            "notes": p.notes,
            "isDispensed": bool(p.is_dispensed),
            "hospitalId": p.hospital_id,
            "hospitalName": p.hospital_name,
        }
        for p in res.scalars().all()
    ]
