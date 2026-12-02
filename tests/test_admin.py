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
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()
    return mock_db


def test_get_staff_list():
    mock_db = _mock_empty_db()
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp = client.get("/api/v1/staff")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
    finally:
        app.dependency_overrides.clear()


def test_get_audit_logs():
    mock_db = _mock_empty_db()
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp = client.get("/api/v1/audit-logs")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
    finally:
        app.dependency_overrides.clear()
