from unittest.mock import AsyncMock, MagicMock
from fastapi.testclient import TestClient
from app.core.database import get_db
from app.core.security import get_password_hash
from app.main import app
from app.models.user import User

client = TestClient(app)


def test_auth_send_otp():
    resp_otp = client.post("/api/v1/auth/send-otp", json={"phone": "+919876543210"})
    assert resp_otp.status_code == 200
    otp_data = resp_otp.json()
    assert otp_data.get("success") is True
    assert "otp_demo" not in otp_data


def test_auth_login_real_password_verification():
    mock_db = AsyncMock()
    user = User(
        id="usr_doc_1",
        email="doctor@vicare.com",
        login_id="doctor@vicare.com",
        name="Duty Doctor",
        password_hash=get_password_hash("Doctor@123"),
        role="Doctor",
        status="Active",
    )

    res = MagicMock()
    res.scalar_one_or_none.return_value = user
    mock_db.execute.return_value = res
    mock_db.commit = AsyncMock()
    app.dependency_overrides[get_db] = lambda: mock_db

    try:
        # 1. Valid password succeeds
        ok_resp = client.post(
            "/api/v1/auth/login",
            json={"identifier": "doctor@vicare.com", "password": "Doctor@123"},
        )
        assert ok_resp.status_code == 200
        data = ok_resp.json()
        assert "access_token" in data
        assert data["user"]["role"] == "Doctor"

        # 2. Wrong password fails with 401
        bad_resp = client.post(
            "/api/v1/auth/login",
            json={"identifier": "doctor@vicare.com", "password": "wrongpassword"},
        )
        assert bad_resp.status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_auth_verify_otp_rejects_invalid():
    mock_db = AsyncMock()
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp_verify = client.post(
            "/api/v1/auth/verify-otp",
            json={"phone": "+919876543210", "otp": "123456"},
        )
        assert resp_verify.status_code == 400
    finally:
        app.dependency_overrides.clear()
