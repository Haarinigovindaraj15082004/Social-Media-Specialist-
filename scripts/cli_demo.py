# scripts/cli_demo.py
# ------------------------------------------------------------
# Simple terminal chatbot for your project.
# - Uses Groq via langchain_groq (model + API key are hard-coded below)
# - If app.db.models.ChatSession/ChatMessage exist, messages are stored in MySQL
#
# Install dependency (once):
#   pip install langchain-groq
#
# Run:
#   python scripts/cli_demo.py -u demo
#   (type 'exit' to quit)
# ------------------------------------------------------------

from __future__ import annotations

import sys
import argparse
from typing import List, Tuple, Optional

# ====== EDIT THESE TWO LINES ======================================
GROQ_API_KEY: str = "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"   # <-- put your real Groq key
MODEL_ID: str = "openai/gpt-oss-20b"               # e.g. "llama-3.1-8b-instant"
# ==================================================================

SYSTEM_PROMPT = (
    "You are Soshie, a friendly social-media assistant. "
    "Be concise, helpful, and specific. If asked for ideas, give short bullet points."
)


def build_llm():
    """Create a ChatGroq LLM client."""
    if not GROQ_API_KEY or GROQ_API_KEY.startswith("PASTE_"):
        print("✖ Please open scripts/cli_demo.py and set GROQ_API_KEY.", file=sys.stderr)
        sys.exit(1)

    try:
        from langchain_groq import ChatGroq
    except Exception as e:
        print("✖ langchain_groq is not installed. Run:  pip install langchain-groq", file=sys.stderr)
        raise

    return ChatGroq(api_key=GROQ_API_KEY, model_name=MODEL_ID, temperature=0.6)


def maybe_open_db():
    """
    Try to open DB session + models.
    Returns (db, ChatSession, ChatMessage) or (None, None, None) if unavailable.
    """
    try:
        from app.db.mysql import SessionLocal, engine, Base  # type: ignore
        import app.db.models as models  # type: ignore

        # Ensure tables exist (no-op if already created)
        Base.metadata.create_all(bind=engine)

        db = SessionLocal()
        return db, models.ChatSession, models.ChatMessage
    except Exception as e:
        # DB not configured or models missing — run in stateless mode
        return None, None, None


def format_history(history: List[Tuple[str, str]], max_pairs: int = 8) -> str:
    """
    Turn [('user','hi'), ('assistant','hello'), ...] into a compact text block.
    Only keep the last max_pairs exchange pairs.
    """
    # keep the tail
    if len(history) > max_pairs * 2:
        history = history[-max_pairs * 2 :]

    lines = []
    for role, content in history:
        prefix = "User" if role == "user" else "Assistant"
        lines.append(f"{prefix}: {content}")
    return "\n".join(lines)


def chat_once(llm, user_id: str, message: str, history: List[Tuple[str, str]]) -> str:
    """Call the LLM with lightweight, plain-text prompting."""
    prompt = (
        f"{SYSTEM_PROMPT}\n\n"
        f"Conversation so far (most recent first):\n"
        f"{format_history(history)}\n\n"
        f"User ({user_id}): {message}\n"
        f"Assistant:"
    )
    try:
        ai_msg = llm.invoke(prompt)  # returns an AIMessage
        text = getattr(ai_msg, "content", None) or str(ai_msg)
        return text.strip()
    except Exception as e:
        return f"(LLM error) {e}"


def main():
    parser = argparse.ArgumentParser(description="Soshie CLI Chatbot")
    parser.add_argument("-u", "--user", default="anon", help="Logical user id to tag the conversation")
    parser.add_argument("--no-db", action="store_true", help="Disable DB persistence even if available")
    args = parser.parse_args()

    llm = build_llm()
    db, ChatSession, ChatMessage = (None, None, None) if args.no_db else maybe_open_db()

    # Start/prepare a session if DB is available
    session = None
    if db and ChatSession and ChatMessage:
        # we’ll create the session lazily on the first user message (so we can title it)
        pass
    else:
        if args.no_db:
            print("ℹ Running without DB persistence (--no-db).")
        else:
            print("ℹ DB models not found; running without persistence.")

    history: List[Tuple[str, str]] = []

    print("(chat) user=%s  |  type 'exit' or Ctrl+C to quit." % args.user)

    try:
        while True:
            try:
                user_text = input("you: ").strip()
            except EOFError:
                print()
                break

            if not user_text:
                continue
            if user_text.lower() in {"exit", "quit"}:
                break

            reply = chat_once(llm, args.user, user_text, history)
            print("bot:", reply)

            # update in-memory history
            history.append(("user", user_text))
            history.append(("assistant", reply))

            # optional DB persistence
            if db and ChatSession and ChatMessage:
                try:
                    if session is None:
                        session = ChatSession(user_id=args.user, title=user_text[:60])
                        db.add(session)
                        db.flush()  # get session.id

                    db.add(ChatMessage(session_id=session.id, role="user", content=user_text))
                    db.add(
                        ChatMessage(
                            session_id=session.id,
                            role="assistant",
                            content=reply,
                            model=MODEL_ID,
                            provider="groq",
                        )
                    )
                    db.commit()
                except Exception as e:
                    db.rollback()
                    # If anything goes wrong, keep chatting but stop trying to persist
                    print(f"⚠ DB persist disabled (error: {e})")
                    db, ChatSession, ChatMessage, session = None, None, None, None

    except KeyboardInterrupt:
        print("\nbye!")

    finally:
        try:
            if db:
                db.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
