from fastapi import APIRouter, HTTPException, status, Response, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from datetime import datetime, timedelta, timezone
import logging
import uuid

from app.core.database import get_db
from app.core.security import (
    hash_password,
    verify_password,
    create_session_token,
    hash_session_token,
)
from app.core.config import settings
from app.models.user import User, Session, DoctorProfile
from app.schemas.auth import (
    PatientLoginRequest,
    PatientLoginResponse,
    PatientRegisterRequest,
    PatientRegisterResponse,
    PatientForgotPasswordRequest,
    PatientForgotPasswordResponse,
    DoctorLoginRequest,
    DoctorLoginResponse,
    DoctorRegisterRequest,
    DoctorRegisterResponse,
    DoctorForgotPasswordRequest,
    DoctorForgotPasswordResponse,
    ErrorResponse,
)
from app.api.deps import require_role

router = APIRouter()
logger = logging.getLogger(__name__)


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite=settings.SESSION_COOKIE_SAMESITE,
        max_age=settings.SESSION_TTL_SECONDS,
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.SESSION_COOKIE_NAME,
        path="/",
    )


@router.post(
    "/patient/auth/register",
    response_model=PatientRegisterResponse,
    responses={409: {"model": ErrorResponse}, 400: {"model": ErrorResponse}},
    status_code=status.HTTP_201_CREATED,
)
async def patient_register(
    request: PatientRegisterRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """Register a new patient account."""
    # Check if email already exists
    result = await db.execute(select(User).where(User.email == request.email))
    existing_user = result.scalar_one_or_none()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    # Create user
    user = User(
        id=uuid.uuid4(),
        email=request.email,
        password_hash=hash_password(request.password),
        role="patient",
        full_name=request.fullName,
        phone=request.phone,
        is_active=True,
        email_verified=False,
    )
    db.add(user)
    await db.flush()

    # Create patient profile
    from app.models.user import PatientProfile
    patient_profile = PatientProfile(user_id=user.id)
    db.add(patient_profile)

    await db.commit()

    # Auto-log in by creating a session
    token = create_session_token(str(user.id), "patient")

    # Store session in database
    db_session = Session(
        id=uuid.uuid4(),
        user_id=user.id,
        token_hash=hash_session_token(token),
        expires_at=datetime.now(timezone.utc)
        + timedelta(seconds=settings.SESSION_TTL_SECONDS),
    )
    db.add(db_session)
    await db.commit()

    _set_session_cookie(response, token)

    return PatientRegisterResponse(
        status="authenticated",
        message="Patient account created successfully.",
    )


@router.post(
    "/patient/auth/login",
    response_model=PatientLoginResponse,
    responses={401: {"model": ErrorResponse}},
)
async def patient_login(
    request: PatientLoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """Authenticate a patient and create a session."""
    result = await db.execute(select(User).where(User.email == request.email))
    user = result.scalar_one_or_none()

    if not user:
        logger.warning("patient_login_failed reason=user_not_found")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        )

    if user.role != "patient":
        logger.warning("patient_login_failed reason=role_mismatch")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        )

    if not verify_password(request.password, user.password_hash):
        logger.warning("patient_login_failed reason=password_mismatch")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive. Please contact support.",
        )

    # Create session
    token = create_session_token(str(user.id), "patient")

    # Store session in database
    db_session = Session(
        id=uuid.uuid4(),
        user_id=user.id,
        token_hash=hash_session_token(token),
        expires_at=datetime.now(timezone.utc)
        + timedelta(seconds=settings.SESSION_TTL_SECONDS),
    )
    db.add(db_session)
    await db.commit()

    _set_session_cookie(response, token)

    return PatientLoginResponse(
        status="authenticated",
        message="Sign in successful.",
    )


@router.post(
    "/patient/auth/forgot-password",
    response_model=PatientForgotPasswordResponse,
)
async def patient_forgot_password(
    request: PatientForgotPasswordRequest,
):
    """Request a password reset for a patient account.

    Always returns success to prevent email enumeration attacks.
    Actual reset email delivery is implemented in Phase 2.
    """
    return PatientForgotPasswordResponse(
        status="ok",
        message=f"If an account exists for {request.email}, a password reset link has been sent.",
    )


# ---- Doctor Registration ----

@router.post(
    "/doctor/auth/register",
    response_model=DoctorRegisterResponse,
    responses={409: {"model": ErrorResponse}, 400: {"model": ErrorResponse}},
    status_code=status.HTTP_201_CREATED,
)
async def doctor_register(
    request: DoctorRegisterRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """Register a new doctor account."""
    # Check if email already exists
    result = await db.execute(select(User).where(User.email == request.email))
    existing_user = result.scalar_one_or_none()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    # Check if registration number already exists
    result = await db.execute(
        select(DoctorProfile).where(
            DoctorProfile.registration_number == request.registrationNumber
        )
    )
    existing_reg = result.scalar_one_or_none()
    if existing_reg:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A doctor with this registration number already exists.",
        )

    # Create user
    user = User(
        id=uuid.uuid4(),
        email=request.email,
        password_hash=hash_password(request.password),
        role="doctor",
        full_name=request.fullName,
        is_active=True,
        email_verified=False,
    )
    db.add(user)
    await db.flush()

    # Create doctor profile
    doctor_profile = DoctorProfile(
        user_id=user.id,
        specialty=request.specialty,
        registration_number=request.registrationNumber,
    )
    db.add(doctor_profile)

    await db.commit()

    # Auto-log in by creating a session
    token = create_session_token(str(user.id), "doctor")

    # Store session in database
    db_session = Session(
        id=uuid.uuid4(),
        user_id=user.id,
        token_hash=hash_session_token(token),
        expires_at=datetime.now(timezone.utc)
        + timedelta(seconds=settings.SESSION_TTL_SECONDS),
    )
    db.add(db_session)
    await db.commit()

    _set_session_cookie(response, token)

    return DoctorRegisterResponse(
        status="authenticated",
        message="Doctor account created successfully.",
    )


# ---- Doctor Login ----

@router.post(
    "/doctor/auth/login",
    response_model=DoctorLoginResponse,
    responses={401: {"model": ErrorResponse}},
)
async def doctor_login(
    request: DoctorLoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """Authenticate a doctor and create a session."""
    result = await db.execute(select(User).where(User.email == request.email))
    user = result.scalar_one_or_none()

    if not user or user.role != "doctor":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect doctor credentials.",
        )

    if not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect doctor credentials.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive. Please contact support.",
        )

    # Create session
    token = create_session_token(str(user.id), "doctor")

    # Store session in database
    db_session = Session(
        id=uuid.uuid4(),
        user_id=user.id,
        token_hash=hash_session_token(token),
        expires_at=datetime.now(timezone.utc)
        + timedelta(seconds=settings.SESSION_TTL_SECONDS),
    )
    db.add(db_session)
    await db.commit()

    _set_session_cookie(response, token)

    return DoctorLoginResponse(
        status="authenticated",
        message="Sign in successful.",
    )


# ---- Doctor Logout ----

@router.post(
    "/doctor/auth/logout",
)
async def doctor_logout(response: Response):
    """Log out a doctor by clearing the session cookie."""
    _clear_session_cookie(response)
    return {"status": "ok", "message": "Logged out successfully."}


# ---- Doctor Forgot Password ----

@router.post(
    "/doctor/auth/forgot-password",
    response_model=DoctorForgotPasswordResponse,
)
async def doctor_forgot_password(
    request: DoctorForgotPasswordRequest,
):
    """Request a password reset for a doctor account.

    Always returns success to prevent email enumeration attacks.
    Actual reset email delivery is implemented in Phase 2.
    """
    return DoctorForgotPasswordResponse(
        status="ok",
        message=f"If an account exists for {request.email}, a password reset link has been sent.",
    )


# ---- Patient Session Verification ----

@router.post(
    "/patient/auth/logout",
)
async def patient_logout(response: Response):
    """Log out a patient by clearing the session cookie."""
    _clear_session_cookie(response)
    return {"status": "ok", "message": "Logged out successfully."}


@router.get(
    "/patient/auth/me",
    response_model=PatientLoginResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def patient_me(
    current_user: User = Depends(require_role(["patient"])),
):
    """Verify patient session and return current patient info."""
    return PatientLoginResponse(
        status="authenticated",
        message=f"Patient session active for {current_user.email}.",
    )


# ---- Doctor Session Verification ----

@router.get(
    "/doctor/auth/me",
    response_model=DoctorLoginResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def doctor_me(
    current_user: User = Depends(require_role(["doctor"])),
):
    """Verify doctor session and return current doctor info."""
    return DoctorLoginResponse(
        status="authenticated",
        message=f"Doctor session active for {current_user.email}.",
    )