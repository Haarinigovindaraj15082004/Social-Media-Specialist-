from typing import Tuple

def generate_caption(topic: str, *, style: str = "friendly", platform: str = "instagram",
                     user_id: str | None = None) -> Tuple[str, str, str]:
    """
    Returns: (caption_text, model_name, provider)
    """
    prompt = (
        "Write a short, catchy social post caption.\n"
        f"Topic: {topic}\n"
        f"Tone: {style}\n"
        f"Platform: {platform}\n"
        "Include one emoji and a clear call-to-action. Keep it under 280 characters."
    )

    try:
        from app.services.llm import chat_once, MODEL
        text = chat_once(prompt, user_id=user_id or "anon")
        model = MODEL
        provider = "groq"
    except Exception as e:
        text = f"✨ {topic} — try it today! #Soshie"
        model = "stub-model"
        provider = f"local-fallback ({e})"

    return text, model, provider

