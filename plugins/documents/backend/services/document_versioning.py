from app.models.personal import DocumentVersion

_VERSIONS: dict[str, list[DocumentVersion]] = {}


def create_version(document_id: str, content_hash: str) -> DocumentVersion:
    versions = _VERSIONS.setdefault(document_id, [])
    next_version = len(versions) + 1
    version = DocumentVersion(document_id=document_id, version=next_version, content_hash=content_hash)
    versions.append(version)
    return version


def list_versions(document_id: str) -> list[DocumentVersion]:
    return list(_VERSIONS.get(document_id, []))


def latest_version(document_id: str) -> DocumentVersion | None:
    versions = _VERSIONS.get(document_id, [])
    return versions[-1] if versions else None


def reset_versions() -> None:
    _VERSIONS.clear()
