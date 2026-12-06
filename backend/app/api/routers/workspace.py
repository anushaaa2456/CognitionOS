from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.entities import User
from app.services.workspace_service import build_workspace_bootstrap

router = APIRouter(tags=["workspace"])


@router.get("/workspace/bootstrap")
def get_workspace_bootstrap(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Hydrate the full React frontend workspace in a single authenticated request."""
    return build_workspace_bootstrap(db, current_user)
