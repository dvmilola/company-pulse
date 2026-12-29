from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin_discovery import router as admin_discovery_router
from app.api.admin_duplicates import router as admin_duplicates_router
from app.api.admin_ingestion import router as admin_ingestion_router
from app.api.admin_metrics import router as admin_metrics_router
from app.api.auth import router as auth_router
from app.api.companies import router as companies_router
from app.api.health import router as health_router

app = FastAPI(title="CompanyPulse", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(companies_router)
app.include_router(admin_ingestion_router)
app.include_router(admin_discovery_router)
app.include_router(admin_duplicates_router)
app.include_router(admin_metrics_router)
