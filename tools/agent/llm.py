"""Optional OpenAI-compatible helper for ambiguous title disambiguation.

Read-only by design: the result is stored for human review and never written
straight into the catalogue. Disabled unless LLM_API_BASE/LLM_API_KEY/LLM_MODEL
are set.
"""
import json
import os
import re
import urllib.request


def available() -> bool:
    return all(os.environ.get(k, "").strip() for k in ("LLM_API_BASE", "LLM_API_KEY", "LLM_MODEL"))


def _post_json(url, payload, headers, timeout=25):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace") or "{}")


def _extract_json(text):
    if not text:
        return None
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:  # noqa: BLE001
        return None


def disambiguate(title: str, year=None, hint=""):
    """Ask the LLM for the most likely film for a messy filename.

    Returns {"title": str, "year": int|None, "confidence": float, "reason": str}
    or None when unavailable / failed.
    """
    if not available() or not title:
        return None
    base = os.environ["LLM_API_BASE"].rstrip("/")
    url = base + "/chat/completions"
    model = os.environ["LLM_MODEL"]
    prompt = (
        "You help identify a film or TV show from a messy local filename candidate.\n"
        f"Candidate: {title!r}\nYear hint: {year!r}\nOther hint: {hint!r}\n"
        "Reply with a single JSON object only: "
        '{"title": "...", "year": 0, "confidence": 0.0, "reason": "..."}. '
        "confidence is 0-1; if you are not sure, use confidence below 0.5. "
        "Use the original release title when possible."
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a careful film metadata assistant. Output JSON only."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + os.environ["LLM_API_KEY"],
    }
    try:
        resp = _post_json(url, payload, headers)
        content = (((resp.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
        obj = _extract_json(content)
        if not obj:
            return None
        out = {
            "title": str(obj.get("title") or "").strip(),
            "year": int(obj["year"]) if str(obj.get("year") or "").isdigit() else None,
            "confidence": float(obj.get("confidence") or 0),
            "reason": str(obj.get("reason") or "")[:300],
        }
        return out if out["title"] else None
    except Exception:  # noqa: BLE001
        return None
