import json
import os
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen

key = os.getenv("GEMINI_API_KEY", "")
history = []


def answer(prompt, search):
    if not key:
        raise ValueError("Open AI setup and connect a Gemini API key for Google answers.")
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    user = {"role":"user", "parts":[{"text":prompt}]}
    payload = {"contents":history + [user], "systemInstruction":{"parts":[{"text":
        "Answer as a personal assistant. For time-sensitive claims use Google Search when available. "
        "Write complete code on request. Distinguish suggested code from tested code. "
        "You are answering only. Never claim to have operated the computer."}]}}
    if search:
        payload["tools"] = [{"google_search":{}}]
    request = Request("https://generativelanguage.googleapis.com/v1beta/models/" + model + ":generateContent",
                      json.dumps(payload).encode(), {"Content-Type":"application/json","x-goog-api-key":key})
    try:
        with urlopen(request, timeout=120) as response:
            data = json.load(response)
    except HTTPError as err:
        raise ValueError(f"Google returned HTTP {err.code}. Check your API key, model availability and quota.") from err
    candidate = next(iter(data.get("candidates", [])), {})
    reply = "\n".join(p["text"] for p in candidate.get("content", {}).get("parts", []) if p.get("text") and not p.get("thought"))
    if not reply:
        raise ValueError("Google returned no answer. Try rephrasing the request.")
    history.extend([user, {"role":"model","parts":[{"text":reply[:12000]}]}])
    del history[:-12]
    sources = [c["web"] for c in candidate.get("groundingMetadata", {}).get("groundingChunks", []) if c.get("web",{}).get("uri")]
    if sources:
        reply += "\n\nSources\n" + "\n".join(s.get("title","Source") + " — " + s["uri"] for s in sources)
    elif search:
        reply += "\n\nGoogle supplied no search sources for this answer."
    return reply
