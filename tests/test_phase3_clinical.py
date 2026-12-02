from unittest.mock import AsyncMock, MagicMock
from fastapi.testclient import TestClient
from app.core.database import get_db
from app.main import app

client = TestClient(app)


def _mock_empty_db():
    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_result.scalar_one_or_none.return_value = None
    mock_db.execute.return_value = mock_result
    return mock_db


def test_get_medical_records():
    mock_db = _mock_empty_db()
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp = client.get("/api/v1/medical-records?patientId=pat_01")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
    finally:
        app.dependency_overrides.clear()


def test_get_prescriptions():
    mock_db = _mock_empty_db()
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp = client.get("/api/v1/prescriptions?patientId=pat_01")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
    finally:
        app.dependency_overrides.clear()


def test_get_lab_tests_and_orders():
    mock_db = _mock_empty_db()
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp_tests = client.get("/api/v1/lab/tests")
        assert resp_tests.status_code == 200
        assert isinstance(resp_tests.json(), list)

        resp_orders = client.get("/api/v1/lab/orders?patientId=pat_01")
        assert resp_orders.status_code == 200
        assert isinstance(resp_orders.json(), list)
    finally:
        app.dependency_overrides.clear()


def test_get_vitals():
    mock_db = _mock_empty_db()
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp = client.get("/api/v1/vitals?patientId=pat_01")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
    finally:
        app.dependency_overrides.clear()


def test_doctor_emergency_leave():
    mock_db = AsyncMock()
    mock_doc = MagicMock()
    mock_doc.id = "doc_01"
    mock_doc.hospital_id = "hosp_01"
    mock_doc.name = "Dr. Sarah Jenkins"
    mock_doc.is_available_today = True

    mock_res = MagicMock()
    mock_res.scalar_one_or_none.return_value = mock_doc
    mock_db.execute.return_value = mock_res
    mock_db.commit = AsyncMock()

    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp_leave = client.post(
            "/api/v1/doctors/doc_01/emergency-leave",
            json={"reason": "Urgent Surgery in Cath Lab"},
        )
        assert resp_leave.status_code == 200
        assert resp_leave.json()["success"] is True
        assert resp_leave.json()["availability"] == "On Emergency Leave"

        resp_resume = client.post("/api/v1/doctors/doc_01/resume-duty")
        assert resp_resume.status_code == 200
        assert resp_resume.json()["success"] is True
        assert resp_resume.json()["availability"] == "Available"
    finally:
        app.dependency_overrides.clear()
