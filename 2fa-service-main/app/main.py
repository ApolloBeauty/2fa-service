import asyncio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import otp, admin, monitoring
from app.db.session import engine
from app.db.models import Base

app = FastAPI(
    title="2FA Service",
    description="Двухфакторная аутентификация для 1С:Предприятие",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(otp.router)
app.include_router(admin.router)
app.include_router(monitoring.router)


@app.on_event("startup")
async def startup():
    for attempt in range(10):
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            print("✅ Database connected and tables created")
            return
        except Exception as e:
            print(f"⏳ DB not ready (attempt {attempt + 1}/10): {e}")
            await asyncio.sleep(3)
    raise RuntimeError("❌ Could not connect to database after 10 attempts")


@app.get("/health")
async def health():
    return {"status": "ok"}
