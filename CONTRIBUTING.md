# Contributing

1. Fork, then `pip install -e ".[dev]"`.
2. Make a focused change with a test. `pytest` must pass.
3. New providers need no code: add an example block to `providers.example.yaml`.
4. Perception changes (voice, face, transcription) should say what recordings they were tried on.
5. Changes that weaken consent or cloud-privacy gates will not be merged.

Good first issues: speaker diarization, a benchmark script, more example transcripts.
