from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import Principal, check_origin, current_principal
from app.core.config import settings
from app.database.session import get_db
from app.models.user import AuthSession
from app.schemas.auth import (
    AccountDeleteRequest,
    LoginRequest,
    PasswordChangeRequest,
    RecoveryRequest,
    RegisterRequest,
    RolesUpdateRequest,
    SessionResponse,
    UserResponse,
)
from app.services import auth_service, rate_limit

router = APIRouter(prefix="/auth", tags=["auth"])


# Outlives the session to show that this browser signed in before. It never signs anyone in.
DEVICE_COOKIE = f"{settings.auth_cookie_name}_device"


def _set_cookie(response: Response, token: str) -> None:
    ttl = int(settings.auth_session_ttl_hours * 3600)
    for name, max_age, path in (
        (settings.auth_cookie_name, ttl, "/"),
        (DEVICE_COOKIE, 365 * 86_400, f"{settings.api_v1_prefix}/auth"),
    ):
        response.set_cookie(
            name,
            token,
            max_age=max_age,
            httponly=True,
            secure=settings.auth_cookie_secure,
            samesite=settings.auth_cookie_samesite,
            path=path,
        )


def _clear_cookie(response: Response) -> None:
    response.delete_cookie(
        settings.auth_cookie_name,
        path="/",
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite=settings.auth_cookie_samesite,
    )


def _body(user, session: AuthSession, recovery_code: str | None = None):
    return SessionResponse(
        user=UserResponse.model_validate(user),
        csrf_token=session.csrf_token,
        recovery_code=recovery_code,
    )


@router.post("/register", response_model=SessionResponse, status_code=201)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> SessionResponse:
    check_origin(request)
    rate_limit.enforce(db, "register", rate_limit.client_address(request))
    rate_limit.ensure_room(db)
    user, session, token, recovery = auth_service.register_user(
        db, payload, request.headers.get("user-agent")
    )
    _set_cookie(response, token)
    return _body(user, session, recovery)


@router.post("/login", response_model=SessionResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> SessionResponse:
    check_origin(request)
    address = rate_limit.client_address(request)
    rate_limit.enforce(db, "sign_in_ip", address)
    rate_limit.enforce(db, "login", f"{address}|{payload.email}")
    device = auth_service.known_device(
        db, payload.email, request.cookies.get(DEVICE_COOKIE)
    )
    if device:
        rate_limit.enforce(db, "device_login", str(device))
    user, session, token = auth_service.login(
        db,
        payload.email,
        payload.password,
        request.headers.get("user-agent"),
        known=device is not None,
    )
    _set_cookie(response, token)
    return _body(user, session)


@router.post("/recover", response_model=SessionResponse)
def recover(
    payload: RecoveryRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> SessionResponse:
    check_origin(request)
    address = rate_limit.client_address(request)
    rate_limit.enforce(db, "sign_in_ip", address)
    rate_limit.enforce(db, "recovery_ip", f"{address}|{payload.email}")
    # Strangers can use up the account's limit, so a browser it knows is counted on its own.
    device = auth_service.known_device(
        db, payload.email, request.cookies.get(DEVICE_COOKIE)
    )
    rate_limit.enforce(db, "recovery_account", str(device or payload.email))
    user, session, token, new_code = auth_service.recover_account(
        db,
        payload.email,
        payload.recovery_code,
        payload.new_password,
        request.headers.get("user-agent"),
    )
    _set_cookie(response, token)
    return _body(user, session, new_code)


@router.get("/me", response_model=SessionResponse)
def me(principal: Principal = Depends(current_principal)) -> SessionResponse:
    return _body(principal.user, principal.session)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> None:
    auth_service.revoke_session(db, principal.session)
    _clear_cookie(response)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: PasswordChangeRequest,
    request: Request,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> None:
    rate_limit.enforce(db, "sensitive", f"pw|{principal.user.id}")
    auth_service.change_password(
        db,
        principal.user,
        principal.session,
        payload.current_password,
        payload.new_password,
    )


@router.put("/roles", response_model=UserResponse)
def update_roles(
    payload: RolesUpdateRequest,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> UserResponse:
    user = auth_service.update_roles(db, principal.user, payload)
    return UserResponse.model_validate(user)


@router.post("/delete-account", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    payload: AccountDeleteRequest,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> None:
    rate_limit.enforce(db, "sensitive", f"del|{principal.user.id}")
    auth_service.delete_account(db, principal.user, payload.password)
    _clear_cookie(response)
