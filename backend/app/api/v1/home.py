"""The signed-in person's home page for one of their roles."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.database.session import get_db
from app.models.user import User
from app.services import role_home

router = APIRouter(tags=["home"])


@router.get("/home")
def home(
    role: str = "",
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    return role_home.home(db, user, role)


@router.get("/history")
def history(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> list[dict]:
    return role_home.history(db, user)
