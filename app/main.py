from fastapi import FastAPI

from app.api.routes_health import router as health_router
from app.api.routes_webhook import router as webhook_router
from app.api.routes_teacher import router as teacher_router

app = FastAPI(title="Teacher WhatsApp Agent")
app.include_router(health_router)
app.include_router(webhook_router)
app.include_router(teacher_router)
