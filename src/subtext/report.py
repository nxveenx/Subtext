from __future__ import annotations


def _t(sec: float) -> str:
    m, s = divmod(int(sec), 60)
    return f"{m}:{s:02d}"


def to_markdown(coaching: dict, provider: str) -> str:
    lines = ["# Conversation coaching report", ""]
    if coaching.get("summary"):
        lines += [coaching["summary"], ""]
    lines.append("> Signals are weak evidence. Treat readings as hypotheses, not facts.")
    lines.append("")
    for m in coaching.get("moments", []):
        lines.append(f"## {_t(float(m.get('start', 0)))} to {_t(float(m.get('end', 0)))}")
        lines.append(m.get("observation", ""))
        readings = m.get("likely_readings") or []
        if readings:
            lines.append("")
            lines.append("Likely readings:")
            for r in readings:
                lines.append(f"- {r.get('label')} ({float(r.get('confidence', 0)):.0%})")
        resp = m.get("suggested_responses") or []
        if resp:
            lines.append("")
            lines.append("Ways to respond:")
            for r in resp:
                lines.append(f"- **{r.get('style')}:** {r.get('text')}")
        lines.append("")
    plan = coaching.get("next_conversation_plan") or []
    if plan:
        lines.append("## Next conversation")
        lines += [f"- {p}" for p in plan]
        lines.append("")
    lines.append(f"_Analysis by provider: {provider}_")
    return "\n".join(lines)
