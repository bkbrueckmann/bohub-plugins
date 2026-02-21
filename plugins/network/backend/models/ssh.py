from typing import Optional

from app.models.base import BaseModel


class SSHExecuteRequest(BaseModel):
    host: str
    command: str
    port: int = 22
    username: Optional[str] = None
    dry_run: bool = True


class SSHExecuteResponse(BaseModel):
    status: str
    output: Optional[str] = None
    error: Optional[str] = None
