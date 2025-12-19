import os
from groq import Groq

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-20b")
TEMP = float(os.getenv("CHAT_TEMPERATURE", "0.5"))
MAX = int(os.getenv("CHAT_MAX_TOKENS", "512"))

def chat_once(message: str, user_id: str = "anon") -> str:
    """
    One-shot chat call to Groq. Returns assistant text or an echo if not configured.
    """
    if not GROQ_API_KEY:
        return f"(No GROQ_API_KEY) Echo: {message}"

    client = Groq(api_key=GROQ_API_KEY)
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": "You are Soshie, a helpful social-media assistant."},
            {"role": "user", "content": message},
        ],
        temperature=TEMP,
        max_tokens=MAX,
    )
    return (resp.choices[0].message.content or "").strip()
