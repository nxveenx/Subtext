# subtext

Free, open-source coach that reads emotional signals in a recorded conversation (words, voice, face) and suggests honest ways to respond. Built for sales calls, negotiations and hard conversations.

> **Status: v0.1, early.** The AI routing, signal fusion, consent gates and CLI are tested. The local perception modules (speech-to-text, voice features, face expressions) follow the public APIs of their libraries but have not been run on real recordings yet. Bug reports welcome.

## Why it is free to run

- **Combine free AI providers.** subtext talks to any OpenAI-compatible endpoint. Add free keys from several providers (Groq, Gemini, OpenRouter free models, Cerebras and others) to `providers.yaml`. When one hits its free-tier limit, the next one takes over, so the free credits add up.
- **Heavy work stays on your machine.** Transcription (faster-whisper), voice analysis (librosa) and face expressions (fer) run locally. Only text and a few numbers go to an LLM. Raw audio and video never leave your computer.
- **Optional offline mode.** Anyone who prefers can add a `local: true` provider such as Ollama.

Free tiers, limits and model names change often. Check each provider's current terms and fix the `model` names in your config. Use only keys that belong to you.

## Quick start

```bash
git clone https://github.com/nxveenx/Subtext && cd subtext
pip install -e ".[audio,face]"        # or just pip install -e . to use a ready transcript
cp providers.example.yaml providers.yaml
export GROQ_API_KEY=...               # free keys, see providers.example.yaml
export GEMINI_API_KEY=...

subtext providers                 # check what is ready
subtext analyze call.mp4 --consent --allow-cloud --goal "close the pilot"
# try it without any media:
subtext analyze --transcript examples/sample_transcript.json --consent --allow-cloud
```

Output: `report.md` (readable) and `report.json`.

Needs `ffmpeg` on your PATH for video and audio files.

## Web version

`web/` is a static page and `api/chat.js` is a tiny proxy (needed because browsers cannot call most AI providers directly). Visitors paste a conversation and their own free API keys; keys are used for the request only and are not stored or logged. Deploy by importing this repo on Vercel (the included `vercel.json` sets it up), and run its tests with `node web/test.js`.

## How it works

1. **Perceive (local):** words with timestamps, voice features (loudness, pitch variation, pauses), facial expression shares.
2. **Fuse:** split into windows and compare each signal to the person's own baseline. A flag means "different from their usual", never "they felt X".
3. **Coach (any LLM):** the model proposes likely readings with confidence, alternative explanations, and ways to respond.

## Guardrails built in

- `--consent` is required: run only on recordings where everyone knows and agrees.
- `--allow-cloud` is required before any cloud provider sees transcript text.
- The coach prompt requires hedged readings and forbids suggesting lies, fake urgency or pressure on vulnerable people. See [ETHICS.md](ETHICS.md).

## Known limits

- Emotion from faces and voices is unreliable and varies by person, culture and recording quality. Treat output as hypotheses.
- No speaker separation yet, so baselines mix everyone who speaks. Works best when one person is the focus.
- Free-tier models vary in quality; JSON replies are retried once if malformed.

## Roadmap

- [ ] Speaker diarization and per-speaker baselines
- [ ] Live mode (rolling windows, short private nudges)
- [ ] Local web UI
- [ ] Benchmark set and accuracy notes for each signal
- [ ] Practice mode (rehearse against an AI counterpart)

## Contributing

Issues and PRs welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). Run `pytest` before opening a PR.

## License

MIT
