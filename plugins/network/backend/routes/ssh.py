from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from plugins.network.backend.models.ssh import SSHExecuteRequest, SSHExecuteResponse
from plugins.network.backend.services.ssh_executor import execute_command

router = APIRouter(prefix="/api/ssh", tags=["ssh"])


@router.post("/execute", response_model=SSHExecuteResponse)
@limiter.limit(rate_limits.ssh_execute)
async def ssh_execute(
    request: Request,
    payload: SSHExecuteRequest,
    user=Depends(require_role(Role.admin)),
) -> SSHExecuteResponse:
    try:
        output, error = execute_command(
            host=payload.host,
            username=payload.username or user.sub,
            port=payload.port,
            command=payload.command,
            dry_run=payload.dry_run,
        )
        return SSHExecuteResponse(
            status="success" if not error else "error",
            output=output,
            error=error,
        )
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
