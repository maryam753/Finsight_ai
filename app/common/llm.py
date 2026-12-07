import os
from dotenv import load_dotenv

load_dotenv()

PROVIDER = os.getenv("LLM_PROVIDER", "groq")
MODEL = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")


PRICE_PER_M_INPUT = float(os.getenv("PRICE_PER_M_INPUT", "0") or 0)
PRICE_PER_M_OUTPUT = float(os.getenv("PRICE_PER_M_OUTPUT", "0") or 0)
USAGE = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}


def reset_usage():
    for k in USAGE:
        USAGE[k] = 0


def _record(usage):
    if usage is None:
        return
    p = int(getattr(usage, "prompt_tokens", 0) or 0)
    c = int(getattr(usage, "completion_tokens", 0) or 0)
    USAGE["calls"] += 1
    USAGE["prompt_tokens"] += p
    USAGE["completion_tokens"] += c
    USAGE["total_tokens"] += int(getattr(usage, "total_tokens", 0) or (p + c))


def get_usage():
    cost = (USAGE["prompt_tokens"] * PRICE_PER_M_INPUT + USAGE["completion_tokens"] * PRICE_PER_M_OUTPUT) / 1e6
    return dict(USAGE, cost_usd=round(cost, 6),
                cost_note="free tier: $0 unless PRICE_PER_M_INPUT and PRICE_PER_M_OUTPUT are set in .env")


def generate(prompt, system=None):
    """Send a message to the model and return its text reply."""
    if PROVIDER == "groq":
        from groq import Groq

        client = Groq(api_key=os.getenv("GROQ_API_KEY"))
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            temperature=0,  # 0 = most predictable answers
        )
        _record(getattr(response, "usage", None))
        return response.choices[0].message.content

    raise ValueError(f"Unknown LLM_PROVIDER: {PROVIDER}")