from datetime import datetime

from app.models.base import BaseModel


class DocumentMeta(BaseModel):
    document_id: str
    filename: str
    mime_type: str = "text/plain"
    source: str = "unknown"
    created_at: datetime = datetime.utcnow()
