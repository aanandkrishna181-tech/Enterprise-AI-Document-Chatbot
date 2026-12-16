
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Conversation, ChatMessage, User
from app.security import get_current_user


router = APIRouter()


# ==========================================
# REQUEST MODELS
# ==========================================

class ConversationCreate(BaseModel):
    title: str = Field(
        default="New Conversation",
        min_length=1,
        max_length=255
    )


class ConversationRename(BaseModel):
    title: str = Field(
        min_length=1,
        max_length=255
    )


class MessageCreate(BaseModel):
    role: str
    text: str = Field(min_length=1, max_length=5000)


# ==========================================
# RESPONSE HELPERS
# ==========================================

def format_message(message):
    return {
        "id": message.id,
        "role": message.role,
        "text": message.text,
        "created_at": message.created_at.isoformat()
    }


def format_conversation(conversation):
    return {
        "conversation_id": conversation.conversation_id,
        "title": conversation.title,
        "created_at": conversation.created_at.isoformat(),
        "updated_at": conversation.updated_at.isoformat()
    }


def get_owned_conversation(
    db: Session,
    conversation_id: str,
    user: User
):
    conversation = (
        db.query(Conversation)
        .filter(
            Conversation.conversation_id == conversation_id,
            Conversation.user_id == user.id
        )
        .first()
    )

    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    return conversation


# ==========================================
# CREATE CONVERSATION
# ==========================================

@router.post("/")
def create_conversation(
    request: ConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    title = request.title.strip()

    if not title:
        raise HTTPException(
            status_code=400,
            detail="Conversation title cannot be empty."
        )

    conversation = Conversation(
        conversation_id=str(uuid.uuid4()),
        user_id=current_user.id,
        title=title
    )

    db.add(conversation)
    db.commit()
    db.refresh(conversation)

    return {
        "message": "Conversation created successfully",
        "conversation": format_conversation(conversation)
    }


# ==========================================
# LIST ONLY THE CURRENT USER'S CONVERSATIONS
# ==========================================

@router.get("/")
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    conversations = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )

    return {
        "total": len(conversations),
        "conversations": [
            format_conversation(item)
            for item in conversations
        ]
    }


# ==========================================
# GET CONVERSATION MESSAGES
# ==========================================

@router.get("/{conversation_id}")
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    conversation = get_owned_conversation(
        db,
        conversation_id,
        current_user
    )

    return {
        "conversation": format_conversation(conversation),
        "messages": [
            format_message(message)
            for message in conversation.messages
        ]
    }


# ==========================================
# RENAME CONVERSATION
# ==========================================

@router.patch("/{conversation_id}")
def rename_conversation(
    conversation_id: str,
    request: ConversationRename,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    conversation = get_owned_conversation(
        db,
        conversation_id,
        current_user
    )

    new_title = request.title.strip()

    if not new_title:
        raise HTTPException(
            status_code=400,
            detail="Conversation title cannot be empty."
        )

    conversation.title = new_title
    conversation.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(conversation)

    return {
        "message": "Conversation renamed successfully",
        "conversation": format_conversation(conversation)
    }


# ==========================================
# SAVE MESSAGE
# ==========================================

@router.post("/{conversation_id}/messages")
def save_message(
    conversation_id: str,
    request: MessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if request.role not in ["user", "assistant"]:
        raise HTTPException(
            status_code=400,
            detail="Role must be user or assistant"
        )

    conversation = get_owned_conversation(
        db,
        conversation_id,
        current_user
    )

    message_text = request.text.strip()

    if not message_text:
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty"
        )

    message = ChatMessage(
        conversation_id=conversation_id,
        role=request.role,
        text=message_text
    )

    if request.role == "user":
        existing_user_message = (
            db.query(ChatMessage)
            .filter(
                ChatMessage.conversation_id == conversation_id,
                ChatMessage.role == "user"
            )
            .first()
        )

        if not existing_user_message:
            conversation.title = message_text[:60]

    conversation.updated_at = datetime.now(timezone.utc)

    db.add(message)
    db.commit()
    db.refresh(message)

    return {
        "message": "Message saved successfully",
        "saved_message": format_message(message)
    }


# ==========================================
# DELETE CONVERSATION
# ==========================================

@router.delete("/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    conversation = get_owned_conversation(
        db,
        conversation_id,
        current_user
    )

    db.delete(conversation)
    db.commit()

    return {
        "message": "Conversation deleted successfully"
    }
