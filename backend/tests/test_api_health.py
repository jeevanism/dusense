"""FastAPI Release 0.1 endpoint smoke tests."""

from fastapi.testclient import TestClient

from dusense.main import app


def test_health_endpoint() -> None:
    client = TestClient(app)
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "dusense-api"
    assert body["odoo_target"] == "20.0-community"
