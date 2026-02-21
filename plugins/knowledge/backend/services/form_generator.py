from app.models.personal import FormRenderRequest, FormRenderResult

_TEMPLATES = {
    "renewal_request": "Antrag fuer {name} mit Kundennummer {customer_id}",
    "address_update": "Adressaenderung: {name}, neue Adresse: {address}",
}


def list_templates() -> list[str]:
    return sorted(_TEMPLATES.keys())


def render_form(request: FormRenderRequest) -> FormRenderResult:
    template = _TEMPLATES.get(request.template_id)
    if not template:
        raise ValueError(f"Unknown template: {request.template_id}")
    rendered = template.format_map({**request.values})
    return FormRenderResult(template_id=request.template_id, rendered_text=rendered)
