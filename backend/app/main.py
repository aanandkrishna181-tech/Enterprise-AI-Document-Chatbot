
from sqlalchemy import inspect, text

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, engine
from app.models import (
    User,
    Conversation,
    ChatMessage,
    PasswordResetToken,
)

from app.api.auth import router as auth_router
from app.api.conversations import router as conversations_router
from app.api.assistant import router as assistant_router


# Create database tables, including password reset tokens.
Base.metadata.create_all(bind=engine)


# ==========================================
# DATABASE MIGRATION
# ==========================================

def migrate_database():
    inspector = inspect(engine)

    if "conversations" not in inspector.get_table_names():
        return

    columns = {
        column["name"]
        for column in inspector.get_columns("conversations")
    }

    with engine.begin() as connection:

        if "user_id" not in columns:
            connection.execute(
                text(
                    "ALTER TABLE conversations "
                    "ADD COLUMN user_id INTEGER "
                    "REFERENCES users(id)"
                )
            )

        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS "
                "ix_conversations_user_id "
                "ON conversations(user_id)"
            )
        )

        connection.execute(
            text(
                """
                UPDATE conversations
                SET user_id = (
                    SELECT id
                    FROM users
                    ORDER BY id ASC
                    LIMIT 1
                )
                WHERE user_id IS NULL
                AND EXISTS (
                    SELECT 1 FROM users
                )
                """
            )
        )


migrate_database()


# ==========================================
# FASTAPI APPLICATION
# ==========================================

app = FastAPI(
    title="Nexora AI",
    description=(
        "Your Intelligent AI Workspace with "
        "General AI and Cloud & DevOps capabilities."
    ),
    version="4.0.0"
)


# ==========================================
# CORS
# ==========================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8080",
        "http://127.0.0.1:8080",
    ],
    allow_credentials=True,
    allow_methods=[
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "OPTIONS",
    ],
    allow_headers=[
        "Content-Type",
        "Authorization",
    ],
)


# ==========================================
# BASIC ENDPOINTS
# ==========================================

@app.get("/")
def home():
    return {
        "message": "Nexora AI",
        "status": "running",
        "version": "4.0.0"
    }


@app.get("/api/health")
def health():
    return {
        "status": "healthy",
        "service": "nexora-ai"
    }


# ==========================================
# API ROUTERS
# ==========================================

app.include_router(
    auth_router,
    prefix="/api/auth",
    tags=["Authentication"]
)

app.include_router(
    conversations_router,
    prefix="/api/conversations",
    tags=["Conversations"]
)

app.include_router(
    assistant_router,
    prefix="/api/assistant",
    tags=["AI Assistant"]
)
