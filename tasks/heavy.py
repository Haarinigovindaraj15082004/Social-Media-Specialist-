# tasks/heavy.py
import os, re
from celery_app import celery

def _fallback_hashtags(text, k=12):
    words = re.findall(r"[A-Za-z][A-Za-z0-9]+", text.lower())
    stop = {"the","and","to","for","of","in","a","an","with","on","is","are","this","that","it","at","from","by","your"}
    uniq=[]
    for w in words:
        if w not in stop and w not in uniq:
            uniq.append(w)
    tags = [f"#{w}" for w in uniq[:k]]
    return tags or ["#content", "#post", "#social", "#trending"]

@celery.task(name="content.generate_hashtags")
def task_generate_hashtags(caption: str):
    """
    Generate up to 15 hashtags using LangChain + Groq (Llama 3.x).
    Falls back to a heuristic list if the LLM call fails.
    """
    try:
        from langchain_groq import ChatGroq
        model_name = os.getenv("LLM_MODEL", "openai/gpt-oss-20b")
        llm = ChatGroq(api_key=os.getenv("GROQ_API_KEY"), model_name=model_name, temperature=0.7)

        prompt = (
            "Generate 12 short, popular social-media hashtags (no spaces, no punctuation, "
            "no explanations). Return them separated by spaces only.\n\n"
            f'Caption: "{caption}"'
        )
        ai_msg = llm.invoke(prompt)         
        text = ai_msg.content or ""
      
        raw = re.split(r"[,\n ]+", text.strip())
        tags = [("#" + t.lstrip("#")) for t in raw if t and len(t) <= 30][:12]
        if not tags:
            tags = _fallback_hashtags(caption)
        return {"hashtags": tags, "provider": "groq", "model": model_name}
    except Exception as e:
        return {"hashtags": _fallback_hashtags(caption), "provider": "fallback", "error": str(e)}
