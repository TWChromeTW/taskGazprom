import os
import statistics
from celery import Celery
from app.database import SyncSessionLocal
from app.models import DeviceData, Device
from sqlalchemy import func
from datetime import datetime
from typing import Optional

CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://redis:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://redis:6379/0")

celery_app = Celery("worker", broker=CELERY_BROKER_URL, backend=CELERY_RESULT_BACKEND)


def calculate_stats(session, filters: list, axis: str) -> dict:
    column = getattr(DeviceData, axis)

    q = session.query(
        func.count(column),
        func.min(column),
        func.max(column),
        func.sum(column)
    ).filter(*filters).first()

    count, c_min, c_max, c_sum = q
    if not count:
        return {"count": 0, "min": None, "max": None, "sum": None, "median": None}

    values = session.query(column).filter(*filters).all()
    val_list = [v[0] for v in values]
    c_median = statistics.median(val_list)

    return {
        "count": count,
        "min": c_min,
        "max": c_max,
        "sum": c_sum,
        "median": c_median
    }


def build_filters(base_filter, from_dt: Optional[str], to_dt: Optional[str]) -> list:
    filters = [base_filter]
    if from_dt:
        filters.append(DeviceData.timestamp >= datetime.fromisoformat(from_dt))
    if to_dt:
        filters.append(DeviceData.timestamp <= datetime.fromisoformat(to_dt))
    return filters


@celery_app.task
def analyze_device_data(device_id: str, axis: str, from_dt: Optional[str] = None, to_dt: Optional[str] = None):
    with SyncSessionLocal() as session:
        filters = build_filters(DeviceData.device_id == device_id, from_dt, to_dt)
        return calculate_stats(session, filters, axis)


@celery_app.task
def analyze_user_data(user_id: int, axis: str, from_dt: Optional[str] = None, to_dt: Optional[str] = None):
    with SyncSessionLocal() as session:
        devices = session.query(Device.id).filter(Device.user_id == user_id).all()
        device_ids = [d[0] for d in devices]

        if not device_ids:
            return {"aggregated": {}, "per_device": {}}

        agg_filters = build_filters(DeviceData.device_id.in_(device_ids), from_dt, to_dt)
        aggregated = calculate_stats(session, agg_filters, axis)

        per_device = {}
        for d_id in device_ids:
            filters = build_filters(DeviceData.device_id == d_id, from_dt, to_dt)
            per_device[d_id] = calculate_stats(session, filters, axis)

        return {"aggregated": aggregated, "per_device": per_device}