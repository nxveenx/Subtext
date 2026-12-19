"""Turn fused windows into coaching using any LLM provider."""
from __future__ import annotations

import json
from dataclasses import asdict

from .llm_router import LLMRouter
from .models import Window

SYSTEM_PROMPT = """You are a communication coach. You receive a timeline of a recorded conversation: \
transcript text plus signals measured relative to the speaker's own baseline (speech rate, loudness, \
pitch variation, pauses, facial expression shares). Help the user understand how the OTHER person \
likely felt and how to respond effectively and honestly.

Rules:
- Signals are weak evidence. Never state an emotion as fact. Give 2 or 3 plausible readings with \
confidence values between 0 and 1, and say what else could explain it (distraction, culture, \
connection quality, personality).
- Base every observation on the provided data. Do not invent quotes, numbers or events.
- Persuasion is welcome: framing, timing, tone, objection handling, and adapting to the person's \
style. Do not suggest lying, fabricated urgency or scarcity, or pressuring someone who seems \
distressed, grieving, impaired or coerced. If the data suggests vulnerability, say so and suggest \
a gentler, honest approach.
- Reply with ONLY a JSON object, no markdown fences."""

SCHEMA_HINT = """JSON shape:
{
  "summary": "2-3 sentences on how the conversation went",
  "moments": [
    {
      "start": 0.0, "end": 10.0,
      "observation": "what changed, grounded in the data",
      "likely_readings": [{"label": "hesitant", "confidence": 0.5}, {"label": "thinking", "confidence": 0.3}],
      "suggested_responses": [{"style": "curious", "text": "..."}, {"style": "direct", "text": "..."}]
    }
  ],
  "next_conversation_plan": ["short bullet", "short bullet"]
}
Pick at most 6 moments, the ones most worth the user's attention."""


class CoachParseError(ValueError):
    pass


def window_payload(windows: list[Window]) -> list[dict]:
    out = []
    for w in windows:
        d = {k: v for k, v in asdict(w).items() if v not in (None, "", [], {})}
        out.append(d)
    return out


def parse_json(text: str) -> dict:
    a, b = text.find("{"), text.rfind("}")
    if a == -1 or b <= a:
        raise CoachParseError(f"No JSON object in model reply: {text[:200]!r}")
    try:
        return json.loads(text[a : b + 1])
    except json.JSONDecodeError as e:
        raise CoachParseError(f"Invalid JSON from model: {e}") from e


def analyze(windows: list[Window], router: LLMRouter, goal: str = "") -> tuple[dict, str]:
    """Return (coaching dict, provider name that answered)."""
    user = (
        f"User's goal for this conversation: {goal or 'not stated'}\n\n"
        f"{SCHEMA_HINT}\n\nTimeline:\n{json.dumps(window_payload(windows), ensure_ascii=False)}"
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
    text, provider = router.chat(messages)
    try:
        return parse_json(text), provider
    except CoachParseError:
        # One retry with a stricter reminder; free models sometimes add prose.
        messages += [
            {"role": "assistant", "content": text},
            {"role": "user", "content": "Reply again with ONLY the JSON object, nothing else."},
        ]
        text, provider = router.chat(messages)
        return parse_json(text), provider
