from contextlib import asynccontextmanager
import logging
import time

from fastapi import FastAPI,HTTPException
from pydantic import BaseModel,Field,ConfigDict

from app.model import HealthModel

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger=logging.getLogger("ai-infra-lab")
health_model=HealthModel()


@asynccontextmanager
async def lifespan(app:FastAPI):
    logger.info("Loading model")

    health_model.load()

    logger.info(
        "Model loaded | version=%s",
        health_model.version
    )

    yield

    logger.info("Inference service shutting down")


app=FastAPI(
    title="AI Infrastructure Health Service",
    version="1.0.0",
    lifespan=lifespan
)


class Telemetry(BaseModel):
    model_config=ConfigDict(extra="forbid")

    cpu:float=Field(ge=0,le=100)
    memory:float=Field(ge=0,le=100)
    disk:float=Field(ge=0,le=100)
    latency:float=Field(ge=0,allow_inf_nan=False)
    error_rate:float=Field(ge=0,le=100)


@app.get("/health")
def health():
    if not health_model.is_ready():
        raise HTTPException(
            status_code=503,
            detail="Model unavailable"
        )

    return {
        "status":"healthy",
        "model_loaded":True,
        "model_version":health_model.version
    }


@app.post("/predict")
def predict(telemetry:Telemetry):
    start=time.perf_counter()

    if not health_model.is_ready():
        raise HTTPException(
            status_code=503,
            detail="Model unavailable"
        )

    result=health_model.predict(
        telemetry.model_dump()
    )

    elapsed=(time.perf_counter()-start)*1000

    logger.info(
        "Inference completed | prediction=%s | duration_ms=%.3f",
        result["prediction"],
        elapsed
    )

    return {
        **result,
        "inference_ms":round(elapsed,3)
    }