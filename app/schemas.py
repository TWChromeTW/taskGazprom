from pydantic import BaseModel

class UserCreate(BaseModel):
    username: str

class DeviceCreate(BaseModel):
    device_id: str

class DataInput(BaseModel):
    x: float
    y: float
    z: float

class TaskResponse(BaseModel):
    task_id: str
