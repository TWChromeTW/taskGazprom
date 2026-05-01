from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from app.database import async_engine, Base, get_db
from app.models import User, Device, DeviceData
from app.schemas import UserCreate, DeviceCreate, DataInput, TaskResponse
from app.worker import analyze_device_data, analyze_user_data, celery_app
from celery.result import AsyncResult
from typing import Optional
from datetime import datetime

app = FastAPI(title="Telemetry Service")

@app.on_event("startup")
async def startup():
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

@app.post("/users/", response_model=dict)
async def create_user(user: UserCreate, db: AsyncSession = Depends(get_db)):
    new_user = User(username=user.username)
    db.add(new_user)
    try:
        await db.commit()
        await db.refresh(new_user)
        return {"user_id": new_user.id}
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=400, detail="Username already exists")

@app.post("/users/{user_id}/devices/", response_model=dict)
async def add_device(user_id: int, device: DeviceCreate, db: AsyncSession = Depends(get_db)):
    new_device = Device(id=device.device_id, user_id=user_id)
    db.add(new_device)
    try:
        await db.commit()
        return {"device_id": new_device.id}
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=400, detail="Device already exists")

@app.post("/devices/{device_id}/data")
async def add_data(device_id: str, payload: DataInput, db: AsyncSession = Depends(get_db)):
    # Автосоздание устройства если не существует (для удобства тестирования)
    from sqlalchemy import select
    result = await db.execute(select(Device).where(Device.id == device_id))
    device = result.scalar_one_or_none()
    if not device:
        device = Device(id=device_id, user_id=None)
        db.add(device)
        await db.flush()

    new_data = DeviceData(
        device_id=device_id,
        x=payload.x,
        y=payload.y,
        z=payload.z
    )
    db.add(new_data)
    await db.commit()
    return {"status": "success"}

@app.post("/analyze/device/{device_id}", response_model=TaskResponse)
async def start_device_analysis(
    device_id: str,
    axis: str,
    from_dt: Optional[datetime] = None,
    to_dt: Optional[datetime] = None
):
    if axis not in ["x", "y", "z"]:
        raise HTTPException(status_code=400, detail="axis must be x, y or z")
    task = analyze_device_data.delay(
        device_id, axis,
        from_dt.isoformat() if from_dt else None,
        to_dt.isoformat() if to_dt else None
    )
    return {"task_id": task.id}

@app.post("/analyze/user/{user_id}", response_model=TaskResponse)
async def start_user_analysis(
    user_id: int,
    axis: str,
    from_dt: Optional[datetime] = None,
    to_dt: Optional[datetime] = None
):
    if axis not in ["x", "y", "z"]:
        raise HTTPException(status_code=400, detail="axis must be x, y or z")
    task = analyze_user_data.delay(
        user_id, axis,
        from_dt.isoformat() if from_dt else None,
        to_dt.isoformat() if to_dt else None
    )
    return {"task_id": task.id}

@app.get("/tasks/{task_id}")
async def get_task_status(task_id: str):
    task_result = AsyncResult(task_id, app=celery_app)
    return {
        "task_id": task_id,
        "status": task_result.status,
        "result": task_result.result if task_result.ready() else None
    }