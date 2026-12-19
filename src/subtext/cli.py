from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import coach, fuse, perception, report
from .config import cloud_providers_in_use, load_providers
from .llm_router import LLMRouter, RouterError


def _find_providers(arg: str | None) -> Path:
    for cand in [arg, "providers.yaml"]:
        if cand and Path(cand).exists():
            return Path(cand)
    sys.exit(
        "No providers.yaml found. Copy providers.example.yaml to providers.yaml, "
        "set your API keys as environment variables, and try again."
    )


def cmd_providers(args) -> int:
    providers = load_providers(_find_providers(args.providers))
    for p in providers:
        kind = "local" if p.local else "cloud"
        status = "ready" if p.usable else f"missing {p.api_key_env}"
        print(f"{p.name:<18} {kind:<6} {p.model:<45} {status}")
    return 0


def cmd_analyze(args) -> int:
    if not args.consent:
        sys.exit(
            "Refusing to run without --consent. Only analyze recordings where everyone "
            "in them knows and agrees, and where your local laws allow it."
        )
    if not args.media and not args.transcript:
        sys.exit("Give a media file, or --transcript transcript.json")

    providers = load_providers(_find_providers(args.providers))
    cloud = cloud_providers_in_use(providers)
    if cloud and not args.allow_cloud:
        sys.exit(
            "These providers would receive the transcript text and numeric features "
            f"(never raw audio or video): {', '.join(cloud)}.\n"
            "Free tiers may log prompts. Re-run with --allow-cloud to accept, or edit "
            "providers.yaml so only local providers are usable."
        )

    # Perception (local)
    if args.transcript:
        segments = perception.load_transcript(args.transcript)
    else:
        print("Transcribing locally...", file=sys.stderr)
        segments = perception.transcribe(args.media, args.whisper_model)

    voice = faces = None
    if args.media and not args.no_voice:
        print("Measuring voice features...", file=sys.stderr)
        voice = perception.voice_features(args.media, args.window)
    if args.media and not args.no_face:
        print("Reading facial expressions...", file=sys.stderr)
        faces = perception.face_readings(args.media)

    duration = max([s.end for s in segments] + [v.end for v in voice or []] + [0.0])
    windows = fuse.build_windows(segments, voice, faces, duration, args.window)

    # Coaching (any provider)
    router = LLMRouter(providers)
    try:
        coaching, provider = coach.analyze(windows, router, args.goal)
    except (RouterError, coach.CoachParseError) as e:
        sys.exit(f"Coaching failed: {e}")

    out = Path(args.out)
    out.with_suffix(".json").write_text(json.dumps(coaching, indent=2, ensure_ascii=False))
    out.with_suffix(".md").write_text(report.to_markdown(coaching, provider))
    print(f"Wrote {out.with_suffix('.md')} and {out.with_suffix('.json')} (provider: {provider})")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="subtext", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("analyze", help="Analyze a recorded conversation")
    a.add_argument("media", nargs="?", help="video or audio file")
    a.add_argument("--transcript", help="JSON transcript; skips local speech-to-text")
    a.add_argument("--providers", help="path to providers.yaml")
    a.add_argument("--goal", default="", help="what you wanted from the conversation")
    a.add_argument("--window", type=float, default=10.0, help="seconds per analysis window")
    a.add_argument("--whisper-model", default="small")
    a.add_argument("--no-voice", action="store_true")
    a.add_argument("--no-face", action="store_true")
    a.add_argument("--consent", action="store_true", help="confirm everyone recorded agreed")
    a.add_argument("--allow-cloud", action="store_true", help="allow cloud providers to see transcript text")
    a.add_argument("--out", default="report", help="output path without extension")
    a.set_defaults(func=cmd_analyze)

    b = sub.add_parser("providers", help="List configured providers and their status")
    b.add_argument("--providers")
    b.set_defaults(func=cmd_providers)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
