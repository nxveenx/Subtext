"""Combine words, voice and face signals into time windows.

Emotional cues are only meaningful relative to a person's own baseline, so
voice and speech-rate features are compared (z-score) against the same
recording's average. A flag means "different from this person's usual", not
"this emotion". Interpretation is left to the coach, which must hedge.

Limitation: v0 has no speaker separation, so baselines mix everyone who speaks.
Best results come from recordings where mostly one person is the focus.
"""
from __future__ import annotations

import math
from collections import Counter

from .models import FaceReading, Segment, VoiceFeatures, Window

Z_THRESHOLD = 1.5
MIN_WINDOWS_FOR_BASELINE = 4


def zscores(values: list[float | None]) -> list[float | None]:
    present = [v for v in values if v is not None]
    if len(present) < MIN_WINDOWS_FOR_BASELINE:
        return [None] * len(values)
    mean = sum(present) / len(present)
    var = sum((v - mean) ** 2 for v in present) / len(present)
    sd = math.sqrt(var)
    if sd == 0:
        return [None] * len(values)
    return [None if v is None else (v - mean) / sd for v in values]


_FLAG_WORDS = {
    "wpm": ("speaking faster than usual", "speaking slower than usual"),
    "rms": ("louder than usual", "quieter than usual"),
    "f0_std": ("more pitch variation than usual", "flatter pitch than usual"),
    "silence_ratio": ("more pauses than usual", "fewer pauses than usual"),
}


def build_windows(
    segments: list[Segment],
    voice: list[VoiceFeatures] | None,
    faces: list[FaceReading] | None,
    duration: float,
    window: float = 10.0,
) -> list[Window]:
    if duration <= 0:
        return []
    n = math.ceil(duration / window)
    windows: list[Window] = []
    voice_by_start = {round(v.start, 3): v for v in (voice or [])}

    for i in range(n):
        start, end = i * window, min((i + 1) * window, duration)
        texts, words = [], 0
        for s in segments:
            mid = (s.start + s.end) / 2
            if start <= mid < end or (i == n - 1 and mid >= end):
                texts.append(s.text.strip())
                words += len(s.text.split())
        span = max(end - start, 1e-6)
        w = Window(start=start, end=end, text=" ".join(texts))
        w.wpm = round(words / span * 60, 1) if words else None

        v = voice_by_start.get(round(start, 3))
        if v:
            w.voice = {"rms": v.rms, "f0_std": v.f0_std, "silence_ratio": v.silence_ratio}

        if faces:
            labels = [f.emotion for f in faces if start <= f.t < end]
            if labels:
                counts = Counter(labels)
                total = sum(counts.values())
                w.face = {k: round(c / total, 2) for k, c in counts.most_common()}
        windows.append(w)

    _flag(windows)
    return windows


def _flag(windows: list[Window]) -> None:
    series = {
        "wpm": [w.wpm for w in windows],
        "rms": [w.voice["rms"] if w.voice else None for w in windows],
        "f0_std": [w.voice["f0_std"] if w.voice else None for w in windows],
        "silence_ratio": [w.voice["silence_ratio"] if w.voice else None for w in windows],
    }
    for key, vals in series.items():
        for w, z in zip(windows, zscores(vals)):
            if z is None or abs(z) < Z_THRESHOLD:
                continue
            up, down = _FLAG_WORDS[key]
            w.flags.append(f"{up if z > 0 else down} (z={z:+.1f})")

    prev_top = None
    for w in windows:
        if not w.face:
            continue
        top, share = next(iter(w.face.items()))
        if prev_top and top != prev_top and share >= 0.5:
            w.flags.append(f"expression shift: {prev_top} to {top}")
        prev_top = top
