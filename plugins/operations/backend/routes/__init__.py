from fastapi import APIRouter
from .backup_auditor import router as backup_auditor_router
from .backups import router as backups_router
from .cve import router as cve_router
from .repair import router as repair_router
from .selfheal import router as selfheal_router
from .personal import router as personal_router
from .snapshots import router as snapshots_router
from .admin import router as admin_router

router = APIRouter()
for r in [backup_auditor_router, backups_router, cve_router, repair_router, selfheal_router, personal_router, snapshots_router, admin_router]:
    router.include_router(r)
