from pathlib import Path

import yaml


def _load_llm_config() -> dict:
    config_path = Path("config/llm.yaml")
    if not config_path.exists():
        return {"provider": "local", "model": "bohub-assistant-mini"}
    return yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}


async def ask_llm(prompt: str, context: dict) -> dict:
    config = _load_llm_config()
    provider = config.get("provider", "local")
    model = config.get("model", "bohub-assistant-mini")

    # Lokaler Fallback, deterministisch fuer Tests.
    response = f"[{provider}/{model}] {prompt[:200]}"
    if "safe_context" in context:
        response = f"{response} | context={context['safe_context'][:120]}"
    if context.get("rag_context"):
        response = f"{response} | rag={str(context['rag_context'])[:200]}"
    return {"provider": provider, "model": model, "response": response}
