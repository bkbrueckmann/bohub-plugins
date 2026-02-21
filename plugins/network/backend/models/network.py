from datetime import datetime

from pydantic import BaseModel, Field


class NetworkHost(BaseModel):
    ip: str
    hostname: str | None = None
    open_ports: list[int] = Field(default_factory=list)
    discovered_at: datetime = Field(default_factory=datetime.utcnow)


class NetworkPortBaseline(BaseModel):
    ip: str
    allowed_ports: list[int] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
