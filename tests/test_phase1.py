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


def test_get_all_hospitals():
    mock_db = _mock_empty_db()
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp = client.get("/api/v1/hospitals")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
    finally:
        app.dependency_overrides.clear()


def test_get_departments():
    mock_db = _mock_empty_db()
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp = client.get("/api/v1/departments")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
    finally:
        app.dependency_overrides.clear()


def test_get_department_names():
    mock_db = _mock_empty_db()
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        resp = client.get("/api/v1/departments/names")
        assert resp.status_code == 200
        data = resp.json()
        assert "All" in data
    finally:
        app.dependency_overrides.clear()
