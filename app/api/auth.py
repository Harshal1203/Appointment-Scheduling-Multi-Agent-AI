from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel, EmailStr
from datetime import timedelta

from app.db.session import get_db
from app.db.models import User, UserRole
from app.core.security import create_access_token
from app.core.dependencies import get_current_user
from app.services.email_service import create_otp, verify_otp, send_otp_email

router = APIRouter(prefix="/auth", tags=["auth"])


# --- Pydantic schemas ---

class OTPRequest(BaseModel):
    email: EmailStr


class OTPVerify(BaseModel):
    email: EmailStr
    code: str


class UserRegister(BaseModel):
    email: EmailStr
    name: str
    role: UserRole
    attributes: dict = {}
    preferences: dict = {}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str
    role: str
    name: str


class UserResponse(BaseModel):
    id: str
    email: str
    name: str
    role: str
    attributes: dict
    preferences: dict


# --- Endpoints ---

@router.post("/request-otp")
async def request_otp(body: OTPRequest, db: AsyncSession = Depends(get_db)):
    """
    Step 1 of login: request an OTP sent to email.
    Works for both existing and new users (new users must register first,
    but orchestrators can pre-register seekers/providers via /auth/register).
    """
    # Check user exists
    result = await db.execute(select(User).where(User.email == body.email.lower()))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No account found for this email. Ask your orchestrator to register you.",
        )

    code = await create_otp(body.email, db)
    await send_otp_email(body.email, code, name=user.name or "")

    return {"message": f"OTP sent to {body.email}", "debug_hint": "Check server logs in development mode"}


@router.post("/verify-otp", response_model=TokenResponse)
async def verify_otp_and_login(body: OTPVerify, db: AsyncSession = Depends(get_db)):
    """
    Step 2 of login: verify OTP, receive JWT access token.
    """
    is_valid = await verify_otp(body.email, body.code, db)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired OTP code.",
        )

    result = await db.execute(select(User).where(User.email == body.email.lower()))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    token = create_access_token(
        data={"sub": str(user.id), "email": user.email, "role": user.role.value},
        expires_delta=timedelta(minutes=480),
    )

    return TokenResponse(
        access_token=token,
        user_id=str(user.id),
        email=user.email,
        role=user.role.value,
        name=user.name or "",
    )


@router.post("/register", response_model=UserResponse)
async def register_user(body: UserRegister, db: AsyncSession = Depends(get_db)):
    """
    Register a new user. In MVP:
    - Orchestrators can call this directly (no auth required for bootstrap)
    - In production, protect this with orchestrator JWT

    TODO: Add require_role("orchestrator") dependency after first orchestrator is seeded.
    """
    # Check duplicate
    result = await db.execute(select(User).where(User.email == body.email.lower()))
    existing = result.scalar_one_or_none()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User with email {body.email} already exists.",
        )

    user = User(
        email=body.email.lower(),
        name=body.name,
        role=body.role,
        attributes=body.attributes,
        preferences=body.preferences,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    return UserResponse(
        id=str(user.id),
        email=user.email,
        name=user.name or "",
        role=user.role.value,
        attributes=user.attributes or {},
        preferences=user.preferences or {},
    )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """Get current user profile."""
    return UserResponse(
        id=str(current_user.id),
        email=current_user.email,
        name=current_user.name or "",
        role=current_user.role.value,
        attributes=current_user.attributes or {},
        preferences=current_user.preferences or {},
    )