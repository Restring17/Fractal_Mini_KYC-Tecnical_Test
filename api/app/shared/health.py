"""`GET /health`: liveness plus a database ping (RNF-10)."""

from typing import Annotated, Literal, Protocol

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from app.shared.database import get_database


class DatabaseProbe(Protocol):
    async def ping(self) -> bool: ...


class HealthResponse(BaseModel):
    """State of the API and of its database."""

    status: Literal["ok", "degraded"]
    database: Literal["up", "down"]


router = APIRouter(tags=["health"])


@router.get(
    "/health",
    summary="Liveness and database check",
    response_description="The API is running and the database answers.",
    responses={
        status.HTTP_200_OK: {
            "content": {
                "application/json": {
                    "examples": {
                        "ok": {
                            "summary": "The database answers",
                            "value": {"status": "ok", "database": "up"},
                        }
                    }
                }
            }
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": HealthResponse,
            "description": "The API is running but the database does not answer.",
            "content": {
                "application/json": {
                    "examples": {
                        "degraded": {
                            "summary": "The database does not answer",
                            "value": {"status": "degraded", "database": "down"},
                        }
                    }
                }
            },
        },
    },
)
async def health(
    response: Response,
    database: Annotated[DatabaseProbe, Depends(get_database)],
) -> HealthResponse:
    """Check that the API is running and that the database answers. Gemini is not called."""
    if await database.ping():
        return HealthResponse(status="ok", database="up")
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(status="degraded", database="down")
