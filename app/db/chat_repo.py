# db/chat_repo.py (SKETCH)
from sqlalchemy.orm import Session
from typing import Optional, List
from app.db.models import ChatSession, ChatMessage  # correct import path

def ensure_session(db: Session, user_id: str, title: Optional[str] = None) -> ChatSession:
    s = db.query(ChatSession).filter_by(user_id=user_id).first()
    if s: return s
    s = ChatSession(user_id=user_id, title=(title[:200] if title else None))
    db.add(s); db.commit(); db.refresh(s); return s

def add_message(db: Session, session_id: int, role: str, content: str,
                model: Optional[str]=None, provider: Optional[str]=None, tokens: Optional[int]=None) -> ChatMessage:
    m = ChatMessage(session_id=session_id, role=role, content=content, model=model, provider=provider, tokens=tokens)
    db.add(m); db.commit(); db.refresh(m); return m

def get_messages(db: Session, session_id: int, limit: int = 50) -> List[ChatMessage]:
    q = (db.query(ChatMessage)
           .filter_by(session_id=session_id)
           .order_by(ChatMessage.created_at.asc())
           .limit(limit))
    return list(q)
