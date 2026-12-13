"""FastAPI dependency functions for authentication and authorization."""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.db import get_db
from app.models.user import User

# Bearer token extractor — auto_error=False so we can return clean 401
bearer_scheme = HTTPBearer(auto_error=False)


def _get_token_payload(
    credentials: HTTPAuthorizationCredentials | None,
) -> dict:
    """Extract and decode the JWT from the Authorization header."""
    if credentials is None:
        raise UnauthorizedError("Authentication token is required.")
    try:
        payload = decode_access_token(credentials.credentials)
        return payload
    except JWTError:
        raise UnauthorizedError("Token is invalid or has expired.")


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Dependency: Returns the authenticated User or raises 401."""
    payload = _get_token_payload(credentials)

    user_id: int | None = payload.get("user_id")
    if user_id is None:
        raise UnauthorizedError("Token payload is malformed.")

    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if user is None:
        raise UnauthorizedError("User not found or account is inactive.")

    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Dependency: Requires the authenticated user to be an Admin."""
    if current_user.role != "admin":
        raise ForbiddenError("This action requires administrator privileges.")
    return current_user


def require_patient(current_user: User = Depends(get_current_user)) -> User:
    """Dependency: Requires the authenticated user to be a Patient."""
    if current_user.role != "patient":
        raise ForbiddenError("This action is restricted to patient accounts.")
    return current_user


def require_doctor(current_user: User = Depends(get_current_user)) -> User:
    """Dependency: Requires the authenticated user to be a Doctor."""
    if current_user.role != "doctor":
        raise ForbiddenError("This action is restricted to doctor accounts.")
    return current_user


def require_patient_ownership(patient_id: int, current_user: User = Depends(get_current_user)) -> User:
    """
    Dependency factory: Ensures a Patient user can only access their OWN patient record.
    Admin users bypass this check.
    Raises 403 (not 404) on ownership violation — do not reveal existence of other records.
    """
    if current_user.role == "admin":
        return current_user
    if current_user.role == "patient":
        if current_user.patient_id != patient_id:
            raise ForbiddenError(
                "You are not authorized to access another patient's records."
            )
        return current_user
    raise ForbiddenError("Access denied.")


# ── Multi-clinic ────────────────────────────────────────────

def require_clinic_admin(current_user: User = Depends(get_current_user)) -> User:
    """Dependency: a clinic owner/receptionist, tied to exactly one clinic."""
    if current_user.role != "clinic_admin" or current_user.clinic_id is None:
        raise ForbiddenError("This action is for clinic administrators.")
    return current_user


def block_clinic_admin(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> None:
    """Router-level guard: clinic admins may ONLY use the clinic-scoped APIs.
    Default-deny keeps every older endpoint (written before clinics existed) from leaking other clinics' data."""
    if credentials is None:
        return
    try:
        role = decode_access_token(credentials.credentials).get("role")
    except JWTError:
        return  # the endpoint's own auth check returns the proper 401
    if role == "clinic_admin":
        raise ForbiddenError("Clinic administrators use the clinic dashboard.")