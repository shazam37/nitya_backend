from pydantic import BaseModel
from typing import Optional, Any
from datetime import datetime
from enum import Enum


class Section(str, Enum):
    WIKI_CHAT = "wiki_chat"
    EMPLOYMENT = "employment"
    SCHEMES = "schemes"
    HEALTH = "health"
    LEGAL = "legal"
    TAX = "tax"
    FINANCE = "finance"
    HOUSING = "housing"
    CONSUMER = "consumer"
    ONBOARDING = "onboarding"


class ConversationCreate(BaseModel):
    section: Section = Section.WIKI_CHAT
    title: Optional[str] = None


class ConversationResponse(BaseModel):
    id: str
    user_id: str
    section: str
    title: Optional[str]
    started_at: datetime
    last_message_at: Optional[datetime]
    is_active: bool


class MessageCreate(BaseModel):
    content: str


class MessageResponse(BaseModel):
    id: str
    conversation_id: str
    role: str  # user | assistant | tool
    content: str
    created_at: datetime


class ConversationWithMessages(BaseModel):
    conversation: ConversationResponse
    messages: list[MessageResponse]


class SSEEvent(BaseModel):
    type: str
    data: Optional[Any] = None
