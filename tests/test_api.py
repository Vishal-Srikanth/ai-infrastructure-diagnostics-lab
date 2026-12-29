import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_health(client):
    response=client.get("/health")

    assert response.status_code==200
    assert response.json()["status"]=="healthy"
    assert response.json()["model_loaded"] is True


@pytest.mark.parametrize("telemetry,expected",[
    (
        {"cpu":20,"memory":30,"disk":40,
         "latency":50,"error_rate":0.5},
        "healthy"
    ),
    (
        {"cpu":85,"memory":85,"disk":82,
         "latency":400,"error_rate":5},
        "degraded"
    ),
    (
        {"cpu":98,"memory":97,"disk":96,
         "latency":900,"error_rate":12},
        "critical"
    )
])
def test_prediction(client,telemetry,expected):
    response=client.post("/predict",json=telemetry)

    assert response.status_code==200

    result=response.json()

    assert result["prediction"]==expected
    assert 0<=result["confidence"]<=1
    assert result["inference_ms"]>=0
    assert result["model_version"]=="1.0.0"


def test_invalid_cpu(client):
    response=client.post("/predict",json={
        "cpu":150,"memory":30,"disk":40,
        "latency":50,"error_rate":0.5
    })

    assert response.status_code==422


def test_missing_feature(client):
    response=client.post("/predict",json={
        "cpu":20,"memory":30,"disk":40,
        "latency":50
    })

    assert response.status_code==422


def test_unknown_endpoint(client):
    response=client.get("/nonexistent")

    assert response.status_code==404


def test_service_remains_healthy(client):
    response=client.get("/health")

    assert response.status_code==200