
import hashlib
import logging
import re
import secrets

from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, PasswordResetToken, utc_now
from app.security import (
    create_access_token,
    hash_password,
    verify_password,
    get_current_user,
)
from app.services.email_service import send_password_reset_email


router = APIRouter()

logger = logging.getLogger(__name__)

RESET_TOKEN_MINUTES = 20


# ==========================================
# REQUEST MODELS
# ==========================================

class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=20, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def format_user(user):
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat(),
    }


def hash_reset_token(token: str) -> str:
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


def is_token_expired(expires_at):
    # SQLite may return a naive datetime even when
    # timezone=True was specified in the model.
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(
            tzinfo=timezone.utc
        )

    return expires_at <= datetime.now(timezone.utc)


# ==========================================
# REGISTER
# ==========================================

@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED
)
def register(
    request: RegisterRequest,
    db: Session = Depends(get_db)
):
    full_name = request.full_name.strip()
    email = request.email.strip().lower()

    if len(full_name) < 2:
        raise HTTPException(
            status_code=400,
            detail="Please enter a valid full name."
        )

    if not re.fullmatch(
        r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
        r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+",
        email
    ):
        raise HTTPException(
            status_code=400,
            detail="Please enter a valid email address."
        )

    if db.query(User).filter(
        User.email == email
    ).first():
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists."
        )

    user = User(
        full_name=full_name,
        email=email,
        hashed_password=hash_password(
            request.password
        ),
    )

    db.add(user)

    try:
        db.commit()
        db.refresh(user)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Unable to create account. Please try again."
        )

    return {
        "message": "Account created successfully.",
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "user": format_user(user),
    }


# ==========================================
# LOGIN
# ==========================================

@router.post("/login")
def login(
    request: LoginRequest,
    db: Session = Depends(get_db)
):
    email = request.email.strip().lower()

    user = (
        db.query(User)
        .filter(User.email == email)
        .first()
    )

    if (
        user is None
        or not user.is_active
        or not verify_password(
            request.password,
            user.hashed_password
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password."
        )

    return {
        "message": "Login successful.",
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "user": format_user(user),
    }


# ==========================================
# FORGOT PASSWORD
# ==========================================

@router.post("/forgot-password")
def forgot_password(
    request: ForgotPasswordRequest,
    db: Session = Depends(get_db)
):
    generic_message = (
        "If an account exists with this email, "
        "a password reset link will be sent."
    )

    email = request.email.strip().lower()

    user = (
        db.query(User)
        .filter(User.email == email)
        .first()
    )

    # Do not reveal whether an account exists.
    if user is None or not user.is_active:
        return {"message": generic_message}

    try:
        # Invalidate previous unused reset tokens.
        previous_tokens = (
            db.query(PasswordResetToken)
            .filter(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None)
            )
            .all()
        )

        for old_token in previous_tokens:
            old_token.used_at = utc_now()

        # Generate a new secure random token.
        raw_token = secrets.token_urlsafe(32)

        token_hash = hash_reset_token(raw_token)

        reset_record = PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=(
                datetime.now(timezone.utc)
                + timedelta(minutes=RESET_TOKEN_MINUTES)
            ),
        )

        db.add(reset_record)
        db.commit()

        frontend_url = (
            __import__("os").getenv(
                "FRONTEND_URL",
                "http://localhost:8080"
            ).rstrip("/")
        )

        reset_link = (
            f"{frontend_url}/?reset_token="
            f"{quote(raw_token)}"
        )

        send_password_reset_email(
            recipient_email=user.email,
            reset_link=reset_link
        )

        return {"message": generic_message}

    except Exception:
        db.rollback()

        logger.exception(
            "Password reset email could not be sent."
        )

        # Keep the response generic to avoid exposing
        # whether the email belongs to an account.
        return {"message": generic_message}


# ==========================================
# RESET PASSWORD
# ==========================================

@router.post("/reset-password")
def reset_password(
    request: ResetPasswordRequest,
    db: Session = Depends(get_db)
):
    token_hash = hash_reset_token(request.token)

    reset_record = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.token_hash == token_hash
        )
        .first()
    )

    if (
        reset_record is None
        or reset_record.used_at is not None
        or is_token_expired(reset_record.expires_at)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset link."
        )

    user = (
        db.query(User)
        .filter(User.id == reset_record.user_id)
        .first()
    )

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to reset this account's password."
        )

    try:
        user.hashed_password = hash_password(
            request.new_password
        )

        reset_record.used_at = utc_now()

        # Invalidate every other outstanding reset token.
        other_tokens = (
            db.query(PasswordResetToken)
            .filter(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.id != reset_record.id,
                PasswordResetToken.used_at.is_(None)
            )
            .all()
        )

        for other_token in other_tokens:
            other_token.used_at = utc_now()

        db.commit()

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to reset password. Please try again."
        )

    return {
        "message": (
            "Password reset successful. "
            "You can now log in with your new password."
        )
    }


# ==========================================
# CURRENT USER PROFILE
# ==========================================

@router.get("/me")
def get_profile(
    current_user: User = Depends(get_current_user)
):
    return {
        "user": format_user(current_user)
    }
