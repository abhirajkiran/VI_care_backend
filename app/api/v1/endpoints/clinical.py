import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.models.clinical import (
    LabOrder,
    LabTestCatalog,
    MedicalRecord,
    Prescription,
    Vital,
)
from app.schemas.clinical import (
    LabOrderItem,
    LabTestCatalogItem,
    MedicalRecordItem,
    PrescriptionItem,
    VitalItem,
)

router = APIRouter()


@router.get("/medical-records", response_model=List[MedicalRecordItem])
async def get_medical_records(
    patientId: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Returns patient clinical history and diagnostic EMR timelines from PostgreSQL."""
    stmt = select(MedicalRecord).order_by(MedicalRecord.date.desc())
    if patientId:
        stmt = stmt.where(MedicalRecord.patient_id == patientId)
    res = await db.execute(stmt)
    rows = res.scalars().all()
    return [
        MedicalRecordItem(
            id=r.id,
            patientId=r.patient_id,
            category=r.category,
            title=r.title,
            doctorName=r.doctor_name,
            department=r.department,
            date=r.date,
            summary=r.summary or "",
            findings=r.findings or [],
            attachmentUrl=r.attachment_url,
            fileType=r.file_type or "PDF",
        )
        for r in rows
    ]


@router.post("/medical-records", response_model=MedicalRecordItem)
async def create_medical_record(
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Creates a new clinical consultation note / EMR record in PostgreSQL."""
    rec = MedicalRecord(
        id=payload.get("id") or f"rec_{uuid.uuid4().hex[:6]}",
        patient_id=payload.get("patientId", ""),
        category=payload.get("category", "consultation"),
        title=payload.get("title", "Clinical Consultation Note"),
        doctor_name=payload.get("doctorName", "Doctor"),
        department=payload.get("department", "General Medicine"),
        date=datetime.utcnow(),
        summary=payload.get("summary", ""),
        findings=payload.get("findings", []),
        attachment_url=payload.get("attachmentUrl"),
        file_type=payload.get("fileType", "PDF"),
    )
    db.add(rec)
    await db.commit()
    await db.refresh(rec)
    return MedicalRecordItem(
        id=rec.id,
        patientId=rec.patient_id,
        category=rec.category,
        title=rec.title,
        doctorName=rec.doctor_name,
        department=rec.department,
        date=rec.date,
        summary=rec.summary or "",
        findings=rec.findings or [],
        attachmentUrl=rec.attachment_url,
        fileType=rec.file_type or "PDF",
    )


@router.get("/prescriptions", response_model=List[PrescriptionItem])
async def get_prescriptions(
    patientId: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Returns active and historical patient prescriptions from PostgreSQL."""
    stmt = select(Prescription).order_by(Prescription.date.desc())
    if patientId:
        stmt = stmt.where(Prescription.patient_id == patientId)
    res = await db.execute(stmt)
    rows = res.scalars().all()
    return [
        PrescriptionItem(
            id=p.id,
            patientId=p.patient_id,
            patientName=p.patient_name,
            patientUhid=p.patient_uhid,
            doctorId=p.doctor_id,
            doctorName=p.doctor_name,
            department=p.department,
            date=p.date,
            items=p.items or [],
            notes=p.notes or "",
            isDispensed=bool(p.is_dispensed),
            hospitalId=p.hospital_id,
            hospitalName=p.hospital_name,
        )
        for p in rows
    ]


@router.post("/prescriptions", response_model=PrescriptionItem)
async def create_prescription(
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Doctor: Saves a digital medical prescription into PostgreSQL."""
    rx = Prescription(
        id=payload.get("id") or f"RX-{uuid.uuid4().int % 90000 + 10000}",
        patient_id=payload.get("patientId", ""),
        patient_name=payload.get("patientName", "Patient"),
        patient_uhid=payload.get("patientUhid") or payload.get("patientUHID"),
        doctor_id=payload.get("doctorId", ""),
        doctor_name=payload.get("doctorName", "Doctor"),
        department=payload.get("department", "General Medicine"),
        date=datetime.utcnow(),
        items=payload.get("items", []),
        notes=payload.get("notes", ""),
        is_dispensed=False,
        hospital_id=payload.get("hospitalId"),
        hospital_name=payload.get("hospitalName"),
    )
    db.add(rx)
    await db.commit()
    await db.refresh(rx)
    return PrescriptionItem(
        id=rx.id,
        patientId=rx.patient_id,
        patientName=rx.patient_name,
        patientUhid=rx.patient_uhid,
        doctorId=rx.doctor_id,
        doctorName=rx.doctor_name,
        department=rx.department,
        date=rx.date,
        items=rx.items or [],
        notes=rx.notes or "",
        isDispensed=bool(rx.is_dispensed),
        hospitalId=rx.hospital_id,
        hospitalName=rx.hospital_name,
    )


@router.get("/lab/tests", response_model=List[LabTestCatalogItem])
@router.get("/lab-tests", response_model=List[LabTestCatalogItem], include_in_schema=False)
async def get_lab_test_catalog(db: AsyncSession = Depends(get_db)):
    """Returns hospital diagnostic lab test catalog from PostgreSQL."""
    res = await db.execute(select(LabTestCatalog).order_by(LabTestCatalog.name))
    return [
        LabTestCatalogItem(
            id=t.id,
            name=t.name,
            code=t.code,
            category=t.category,
            price=t.price,
            tatHours=t.tat_hours,
            isFastingRequired=t.is_fasting_required,
            normalRange=t.normal_range,
        )
        for t in res.scalars().all()
    ]


@router.get("/lab/orders", response_model=List[LabOrderItem])
@router.get("/lab-orders", response_model=List[LabOrderItem], include_in_schema=False)
async def get_lab_orders(
    patientId: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Returns laboratory orders & test results from PostgreSQL."""
    stmt = select(LabOrder).order_by(LabOrder.date.desc())
    if patientId:
        stmt = stmt.where(LabOrder.patient_id == patientId)
    res = await db.execute(stmt)
    return [
        LabOrderItem(
            id=o.id,
            patientId=o.patient_id,
            patientName=o.patient_name,
            patientUHID=o.patient_uhid or "",
            doctorId=o.doctor_id or "",
            doctorName=o.doctor_name,
            department=o.department or "Diagnostics Lab",
            testName=o.test_name,
            date=o.date,
            status=o.status,
            results=o.results or [],
            remarks=o.remarks,
            technicianRemarks=o.technician_remarks,
        )
        for o in res.scalars().all()
    ]


@router.get("/lab-reports", response_model=List[LabOrderItem])
async def get_lab_reports(
    patientId: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Alias for patient mobile lab reports from PostgreSQL."""
    return await get_lab_orders(patientId=patientId, db=db)


@router.post("/lab/orders", response_model=LabOrderItem)
@router.post("/lab-orders", response_model=LabOrderItem, include_in_schema=False)
async def create_lab_order(
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Doctor: Orders a new diagnostic lab test saved in PostgreSQL."""
    order = LabOrder(
        id=payload.get("id") or f"LAB-{uuid.uuid4().int % 9000 + 1000}",
        patient_id=payload.get("patientId", ""),
        patient_name=payload.get("patientName", "Patient"),
        patient_uhid=payload.get("patientUHID") or payload.get("patientUhid") or "",
        doctor_id=payload.get("doctorId", ""),
        doctor_name=payload.get("doctorName", "Doctor"),
        department=payload.get("department", "Diagnostics Lab"),
        test_name=payload.get("testName", "Diagnostic Test"),
        date=datetime.utcnow(),
        status=payload.get("status", "Ordered"),
        results=payload.get("results", []),
        remarks=payload.get("remarks"),
    )
    db.add(order)
    await db.commit()
    await db.refresh(order)
    return LabOrderItem(
        id=order.id,
        patientId=order.patient_id,
        patientName=order.patient_name,
        patientUHID=order.patient_uhid or "",
        doctorId=order.doctor_id or "",
        doctorName=order.doctor_name,
        department=order.department or "Diagnostics Lab",
        testName=order.test_name,
        date=order.date,
        status=order.status,
        results=order.results or [],
        remarks=order.remarks,
        technicianRemarks=order.technician_remarks,
    )


@router.patch("/lab/orders/{order_id}/status", response_model=LabOrderItem)
@router.patch("/lab-orders/{order_id}/status", response_model=LabOrderItem, include_in_schema=False)
async def update_lab_order_status(
    order_id: str,
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Updates lab order status & stores test results in PostgreSQL."""
    res = await db.execute(select(LabOrder).where(LabOrder.id == order_id))
    order = res.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Lab order not found")

    if "status" in payload:
        order.status = payload["status"]
    if "results" in payload:
        order.results = payload["results"]
    if "remarks" in payload:
        order.remarks = payload["remarks"]
    if "technicianRemarks" in payload:
        order.technician_remarks = payload["technicianRemarks"]

    await db.commit()
    await db.refresh(order)
    return LabOrderItem(
        id=order.id,
        patientId=order.patient_id,
        patientName=order.patient_name,
        patientUHID=order.patient_uhid or "",
        doctorId=order.doctor_id or "",
        doctorName=order.doctor_name,
        department=order.department or "Diagnostics Lab",
        testName=order.test_name,
        date=order.date,
        status=order.status,
        results=order.results or [],
        remarks=order.remarks,
        technicianRemarks=order.technician_remarks,
    )


@router.get("/vitals", response_model=List[VitalItem])
async def get_vitals(
    patientId: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Returns patient clinical vitals history from PostgreSQL."""
    stmt = select(Vital).order_by(Vital.recorded_at.desc())
    if patientId:
        stmt = stmt.where(Vital.patient_id == patientId)
    res = await db.execute(stmt)
    return [
        VitalItem(
            id=v.id,
            patientId=v.patient_id,
            recordedAt=v.recorded_at,
            bloodPressure=v.blood_pressure,
            heartRate=v.heart_rate,
            temperature=v.temperature,
            spo2=v.spo2,
            respiratoryRate=v.respiratory_rate,
            weight=v.weight,
            height=v.height,
            recordedBy=v.recorded_by,
        )
        for v in res.scalars().all()
    ]


@router.post("/vitals", response_model=VitalItem)
async def record_vitals(
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Records patient vital signs into PostgreSQL."""
    v = Vital(
        id=payload.get("id") or f"vit_{uuid.uuid4().hex[:6]}",
        patient_id=payload.get("patientId", ""),
        recorded_at=datetime.utcnow(),
        blood_pressure=payload.get("bloodPressure", "120/80"),
        heart_rate=int(payload.get("heartRate", 72)),
        temperature=float(payload.get("temperature", 98.6)),
        spo2=int(payload.get("spo2", 98)),
        respiratory_rate=int(payload.get("respiratoryRate", 16)),
        weight=float(payload.get("weight", 70.0)),
        height=float(payload.get("height", 175.0)),
        recorded_by=payload.get("recordedBy", "Staff Nurse"),
    )
    db.add(v)
    await db.commit()
    await db.refresh(v)
    return VitalItem(
        id=v.id,
        patientId=v.patient_id,
        recordedAt=v.recorded_at,
        bloodPressure=v.blood_pressure,
        heartRate=v.heart_rate,
        temperature=v.temperature,
        spo2=v.spo2,
        respiratoryRate=v.respiratory_rate,
        weight=v.weight,
        height=v.height,
        recordedBy=v.recorded_by,
    )
