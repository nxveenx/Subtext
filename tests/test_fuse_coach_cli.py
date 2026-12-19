import json

import httpx
import pytest

from subtext import cli, coach, fuse
from subtext.models import FaceReading, Segment, VoiceFeatures


def test_zscores_needs_baseline_and_variance():
    assert fuse.zscores([1, 2, 3]) == [None, None, None]
    assert fuse.zscores([5, 5, 5, 5]) == [None] * 4
    z = fuse.zscores([1, 1, 1, 1, 1, 1, 1, 10])
    assert z[-1] > 2


def test_windows_group_text_and_wpm():
    segs = [Segment(0, 4, "one two three four"), Segment(11, 14, "five six")]
    ws = fuse.build_windows(segs, None, None, duration=20, window=10)
    assert len(ws) == 2
    assert ws[0].text == "one two three four"
    assert ws[0].wpm == 24.0  # 4 words in 10 seconds
    assert ws[1].text == "five six"


def test_voice_outlier_is_flagged_relative_to_baseline():
    voice = [VoiceFeatures(i * 10, i * 10 + 10, rms=0.1, f0_std=20, silence_ratio=0.2) for i in range(8)]
    voice[5] = VoiceFeatures(50, 60, rms=0.1, f0_std=20, silence_ratio=0.9)
    ws = fuse.build_windows([], voice, None, duration=80, window=10)
    assert any("more pauses" in f for f in ws[5].flags)
    assert not ws[0].flags


def test_expression_shift_flagged():
    faces = [FaceReading(t, "neutral", 0.9) for t in range(0, 10, 2)] + [
        FaceReading(t, "surprise", 0.8) for t in range(10, 20, 2)
    ]
    ws = fuse.build_windows([], None, faces, duration=20, window=10)
    assert "expression shift: neutral to surprise" in ws[1].flags


def test_parse_json_tolerates_prose_around_object():
    assert coach.parse_json('Sure! {"a": 1} hope that helps')["a"] == 1
    with pytest.raises(coach.CoachParseError):
        coach.parse_json("no json here")


GOOD = {
    "summary": "Buyer hesitated on price.",
    "moments": [
        {
            "start": 30,
            "end": 40,
            "observation": "Price reaction.",
            "likely_readings": [{"label": "hesitant", "confidence": 0.6}],
            "suggested_responses": [{"style": "curious", "text": "What were you expecting?"}],
        }
    ],
    "next_conversation_plan": ["Lead with the five-seat trial"],
}


def test_cli_end_to_end_with_mock_provider(tmp_path, monkeypatch):
    prov = tmp_path / "providers.yaml"
    prov.write_text(
        "providers:\n  - name: fake\n    base_url: https://fake.test/v1\n    model: m\n    local: true\n"
    )
    # Intercept the real HTTP client the CLI builds.
    real_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda *a, **k: real_client(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(
                    200, json={"choices": [{"message": {"content": "Here: " + json.dumps(GOOD)}}]}
                )
            )
        ),
    )
    out = tmp_path / "rep"
    rc = cli.main(
        [
            "analyze",
            "--transcript", "examples/sample_transcript.json",
            "--providers", str(prov),
            "--consent",
            "--goal", "close a pilot",
            "--out", str(out),
        ]
    )
    assert rc == 0
    md = out.with_suffix(".md").read_text()
    assert "hesitant (60%)" in md
    assert "What were you expecting?" in md


def test_cli_refuses_without_consent(tmp_path):
    with pytest.raises(SystemExit) as e:
        cli.main(["analyze", "--transcript", "examples/sample_transcript.json"])
    assert "--consent" in str(e.value)


def test_cli_requires_allow_cloud_for_cloud_providers(tmp_path, monkeypatch):
    monkeypatch.setenv("G_KEY", "x")
    prov = tmp_path / "providers.yaml"
    prov.write_text(
        "providers:\n  - name: groq\n    base_url: https://g.test/v1\n    model: m\n    api_key_env: G_KEY\n"
    )
    with pytest.raises(SystemExit) as e:
        cli.main(
            ["analyze", "--transcript", "examples/sample_transcript.json",
             "--providers", str(prov), "--consent"]
        )
    assert "--allow-cloud" in str(e.value)
