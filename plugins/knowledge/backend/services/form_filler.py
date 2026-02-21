from __future__ import annotations

from app.models.personal import FormRenderRequest
from app.services.form_generator import render_form


def fill(template_id: str, values: dict[str, str]) -> dict:
    result = render_form(FormRenderRequest(template_id=template_id, values=values))
    return result.model_dump()
