"""Local, free perception: transcription, voice features, face expressions.

Everything here runs on the user's machine; raw audio and video are never sent
to any provider. Heavy dependencies are imported lazily so the rest of the
package works without them (for example with a ready-made transcript).

Install extras as needed:  pip install "subtext[audio]"  and/or  "subtext[face]"
Needs ffmpeg on PATH for audio extraction.

NOTE: v0 status. These functions follow the public APIs of faster-whisper,
librosa and fer but have not been run end to end against real recordings yet.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from .models import FaceReading, Segment, VoiceFeatures


class MissingDependency(RuntimeError):
    pass


def load_transcript(path: str | Path) -> list[Segment]:
    """Load segments from JSON: [{"start": 0, "end": 4.2, "text": "..."}, ...]."""
    data = json.loads(Path(path).read_text())
    return [Segment(float(s["start"]), float(s["end"]), str(s["text"])) for s in data]


def _need_ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise MissingDependency("ffmpeg not found on PATH. Install it from https://ffmpeg.org")
    return exe


def extract_audio(media: str | Path, out_wav: str | Path) -> None:
    subprocess.run(
        [_need_ffmpeg(), "-y", "-i", str(media), "-ac", "1", "-ar", "16000", str(out_wav)],
        check=True,
        capture_output=True,
    )


def transcribe(media: str | Path, model_size: str = "small") -> list[Segment]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise MissingDependency('Run: pip install "subtext[audio]"') from e
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(str(media))
    return [Segment(s.start, s.end, s.text) for s in segments]


def voice_features(media: str | Path, window: float = 10.0) -> list[VoiceFeatures]:
    try:
        import librosa
        import numpy as np
    except ImportError as e:
        raise MissingDependency('Run: pip install "subtext[audio]"') from e

    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "audio.wav"
        extract_audio(media, wav)
        y, sr = librosa.load(str(wav), sr=16000, mono=True)

    out: list[VoiceFeatures] = []
    total = len(y) / sr
    for i in range(math.ceil(total / window)):
        a, b = int(i * window * sr), int(min((i + 1) * window, total) * sr)
        chunk = y[a:b]
        if len(chunk) < sr:  # under one second: too little to measure
            continue
        rms = float(np.sqrt(np.mean(chunk**2)))
        f0 = librosa.yin(chunk, fmin=65, fmax=400, sr=sr)
        f0_std = float(np.std(f0))
        voiced = librosa.effects.split(chunk, top_db=30)
        speech = sum(e - s for s, e in voiced)
        silence_ratio = float(1 - speech / len(chunk))
        out.append(VoiceFeatures(i * window, min((i + 1) * window, total), rms, f0_std, silence_ratio))
    return out


def face_readings(media: str | Path, every: float = 2.0) -> list[FaceReading]:
    try:
        import cv2
        from fer import FER
    except ImportError as e:
        raise MissingDependency('Run: pip install "subtext[face]"') from e

    detector = FER(mtcnn=False)
    cap = cv2.VideoCapture(str(media))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    n_frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    duration = n_frames / fps
    out: list[FaceReading] = []
    t = 0.0
    while t < duration:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        top = detector.top_emotion(frame)
        if top and top[0]:
            out.append(FaceReading(t, top[0], float(top[1] or 0)))
        t += every
    cap.release()
    return out
