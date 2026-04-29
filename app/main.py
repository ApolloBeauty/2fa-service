import asyncio
from fastapi import FastAPI
from app.routers import otp
from app.db.session import engine
from app.db.models import Base

app = FastAPI(title="2FA Service")
app.include_router(otp.router)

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