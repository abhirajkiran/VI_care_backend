from datetime import date, datetime
from unittest.mock import AsyncMock, MagicMock
from fastapi.testclient import TestClient
from app.core.database import get_db
from app.main import app
from app.models.billing_pharmacy import Invoice
from app.models.patient import Patient
from app.models.user import User

client = TestClient(app)


def test_google_login():
    mock_db = AsyncMock()
    user = User(
        id="usr_google_1",
        email="aravind@gmail.com",
        login_id="aravind@gmail.com",
        name="Aravind",
        password_hash="hashed",
        role="patient",
        patient_id="pat_01",
        status="Active",
    )
    pat = Patient(
        id="pat_01",
        uhid="PT-10001",
        name="Aravind",
        email="aravind@gmail.com",
        phone="+919876543210",
        gender="Male",
        blood_group="O+",
    )

    res_u = MagicMock()
    res_u.scalar_one_or_none.return_value = user
    res_p = MagicMock()
    res_p.scalar_one_or_none.return_value = pat
    mock_db.execute.side_effect = [res_u, res_p]

    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp = client.post(
            "/api/v1/auth/google",
            json={"email": "aravind@gmail.com", "name": "Aravind"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "token" in data
        assert data["user"]["email"] == "aravind@gmail.com"
    finally:
        app.dependency_overrides.clear()


def test_patient_crud_mocked():
    mock_db = AsyncMock()
    real_patient = Patient(
        id="pat_test",
        uhid="PT-9999",
        name="Test Patient",
        phone="+91 99999 88888",
        email="test@patient.com",
        gender="Male",
        blood_group="B+",
        address="123 Street",
        date_of_birth=date(1995, 1, 1),
    )

    res = MagicMock()
    res.scalar_one_or_none.return_value = real_patient
    mock_db.execute.return_value = res
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()
    mock_db.delete = AsyncMock()

    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp_create = client.post(
            "/api/v1/patients",
            json={"name": "Test Patient", "phone": "+91 99999 88888"},
        )
        assert resp_create.status_code == 200
        assert resp_create.json()["name"] == "Test Patient"

        resp_update = client.patch(
            "/api/v1/patients/pat_test",
            json={"address": "New Address"},
        )
        assert resp_update.status_code == 200
        assert resp_update.json()["address"] == "New Address"

        resp_delete = client.delete("/api/v1/patients/pat_test")
        assert resp_delete.status_code == 200
        assert resp_delete.json()["success"] is True
    finally:
        app.dependency_overrides.clear()


def test_billing_and_payments():
    mock_db = AsyncMock()
    inv = Invoice(
        id="INV-1001",
        invoice_number="INV-1001",
        patient_id="pat_01",
        patient_name="Test Patient",
        date=datetime.utcnow(),
        services=[],
        subtotal=500.0,
        insurance_covered=0.0,
        paid_amount=0.0,
        balance=500.0,
        status="pending",
    )

    res_list = MagicMock()
    res_list.scalars.return_value.all.return_value = [inv]
    res_one = MagicMock()
    res_one.scalar_one_or_none.return_value = inv

    mock_db.execute.side_effect = [res_list, res_one]
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()

    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp_inv = client.get("/api/v1/billing/invoices?patientId=pat_01")
        assert resp_inv.status_code == 200
        data = resp_inv.json()
        assert len(data) == 1
        assert data[0]["id"] == "INV-1001"

        resp_pay = client.post(
            "/api/v1/billing/pay",
            json={"billId": "INV-1001", "amount": 200.0, "paymentMethod": "UPI"},
        )
        assert resp_pay.status_code == 200
        assert resp_pay.json()["paidAmount"] == 200.0
    finally:
        app.dependency_overrides.clear()


def test_pharmacy_inventory_and_prescriptions():
    mock_db = AsyncMock()
    res_empty = MagicMock()
    res_empty.scalars.return_value.all.return_value = []
    mock_db.execute.return_value = res_empty

    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp_meds = client.get("/api/v1/pharmacy/inventory")
        assert resp_meds.status_code == 200
        assert isinstance(resp_meds.json(), list)

        resp_rx = client.get("/api/v1/pharmacy/prescriptions?patientId=pat_01")
        assert resp_rx.status_code == 200
        assert isinstance(resp_rx.json(), list)
    finally:
        app.dependency_overrides.clear()
