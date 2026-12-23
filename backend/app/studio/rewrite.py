"""Bullet rewrites (test T2.4). The AI may rephrase, but every number, tool and name in a
suggestion must already be in the original bullet. A missing result becomes "[number]" for
the person to fill in. Bullets are personal data, so only Groq is asked.
"""

import re

from pydantic import BaseModel, Field

from app.ai.llm import LLMError, LLMRouter
from app.studio.keywords import CASING

SYSTEM = """You improve resume bullet points. Reply with one JSON object.
For each bullet:
- Start with a strong past-tense action verb. Keep it to one line or two (12-30 words).
- Make the impact clear: what was done, how, and the result.
- Use ONLY facts in the original bullet. Never add numbers, percentages, tools, companies,
  products or names that are not in it.
- If the result has no number, put a placeholder like [number] or [%] where it belongs.
- Use a target keyword only if the original bullet already supports it.
- No "I", "my" or "we". No buzzwords like "synergy" or "passionate".
Reply: {"rewrites": [{"key": "...", "text": "...", "reason": "short reason"}]}"""

MAX_BULLETS = 12
NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")
PLACEHOLDER_RE = re.compile(r"\[[^\]]{1,30}\]")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9+#./&-]*")


class BulletIn(BaseModel):
    key: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=3, max_length=400)


class RewriteRequest(BaseModel):
    bullets: list[BulletIn] = Field(min_length=1, max_length=MAX_BULLETS)


class RewriteError(ValueError):
    pass


def invented_facts(original: str, suggestion: str) -> list[str]:
    """Numbers, tools and names in the suggestion that the original doesn't have."""
    src = original.lower()
    body = PLACEHOLDER_RE.sub(" ", suggestion)
    found: list[str] = []
    src_numbers = {n.replace(",", "") for n in NUM_RE.findall(original)}
    for n in NUM_RE.findall(body):
        if n.replace(",", "") not in src_numbers:
            found.append(n)
    words = WORD_RE.findall(body)
    for i, w in enumerate(words):
        bare = w.strip(".,;:&-/")
        if not bare:
            continue
        is_tool = bare.lower() in CASING
        # A capital letter after the first word, or inside a word (e.g. "GA4", "HubSpot").
        is_name = (i > 0 and bare[0].isupper()) or any(c.isupper() for c in bare[1:])
        if (is_tool or is_name) and bare.lower() not in src:
            found.append(bare)
    return list(dict.fromkeys(found))


def rewrite_bullets(
    req: RewriteRequest, llm: LLMRouter, keywords: list[str] | None = None
) -> list[dict]:
    if not llm.can_take_personal_data():
        raise RewriteError("AI rewrites need the Groq key on the server (see setup guide).")
    listing = "\n".join(f"{b.key}: {b.text}" for b in req.bullets)
    target = ", ".join((keywords or [])[:20]) or "none"
    user = f"Target keywords: {target}\n\nBullets (key: text):\n{listing}"
    try:
        data = llm.complete_json(SYSTEM, user, personal_data=True)
    except LLMError as exc:
        raise RewriteError("The AI couldn't suggest rewrites. Try again in a minute.") from exc

    by_key = {str(r.get("key")): r for r in data.get("rewrites", []) if isinstance(r, dict)}
    out = []
    for b in req.bullets:
        r = by_key.get(b.key) or {}
        text = " ".join(str(r.get("text") or "").split())
        result = {"key": b.key, "original": b.text, "suggestion": None, "reason": ""}
        if not text or text == b.text.strip():
            result["reason"] = "No better wording found."
        elif len(text.split()) > 40:
            result["reason"] = "The suggestion was too long, so it was skipped."
        elif extra := invented_facts(b.text, text):
            result["reason"] = (
                "Skipped: the suggestion added details that aren't in your bullet ("
                + ", ".join(extra[:3])
                + ")."
            )
        else:
            result["suggestion"] = text
            result["reason"] = str(r.get("reason") or "")[:160]
        out.append(result)
    return out
