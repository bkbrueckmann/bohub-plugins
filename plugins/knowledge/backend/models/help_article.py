from app.models.base import BaseModel


class HelpArticle(BaseModel):
    id: str
    title: str
    content: str
    tags: list[str] = []
