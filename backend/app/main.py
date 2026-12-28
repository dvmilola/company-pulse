from fastapi import FastAPI

from app.api.admin_ingestion import router as admin_ingestion_router
from app.api.auth import router as auth_router
from app.api.companies import router as companies_router
from app.api.health import router as health_router

app = FastAPI(title="CompanyPulse", version="0.1.0")
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(companies_router)
app.include_router(admin_ingestion_router)
