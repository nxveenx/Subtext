from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Segment:
    start: float
    end: float
    text: str


@dataclass
class VoiceFeatures:
    """Acoustic features for one time window."""
    start: float
    end: float
    rms: float            # loudness
    f0_std: float         # pitch variation (Hz)
    silence_ratio: float  # share of the window that is silence


@dataclass
class FaceReading:
    t: float
    emotion: str
    score: float


@dataclass
class Window:
    start: float
    end: float
    text: str = ""
    wpm: float | None = None
    voice: dict | None = None
    face: dict | None = None
    flags: list[str] = field(default_factory=list)
