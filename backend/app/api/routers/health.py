from fastapi import APIRouter

from app.schemas.errors import ErrorResponse
from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", responses={500: {"model": ErrorResponse}})
async def health() -> HealthResponse:
    """Check whether the API process can serve requests."""
    return HealthResponse(status="ok")
