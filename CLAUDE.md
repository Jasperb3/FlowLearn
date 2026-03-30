# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**FlowLearn** — a voice-enabled learning tool combining Kokoro TTS with local Ollama LLMs. Supports two conversation modes: **Deep** (5-step pipeline: prompt enhancement → initial response → probing questions → streamed synthesised answer → TTS) and **Quick** (direct LLM stream → TTS). Audio auto-plays during streaming with full playback controls (pause, seek, speed, paragraph navigation). Includes RSVP speed reading with ORP for simultaneous audio+visual learning.

## Running the Application

```bash
source .venv/bin/activate

# Web UI (recommended)
python server.py                    # → http://localhost:8000

# CLI mode
python ollama_discussion.py
python ollama_discussion.py --resume last

# Manage voice config
python voice_config.py info
python voice_config.py create
python voice_config.py chains
```

## Running Tests

```bash
.venv/bin/python -m pytest tests/ -v
```

## Architecture

### Streaming Pipeline (`ollama_discussion.py`)

The primary entrypoint. Per user message:
1. `enhance_user_query()` — LLM rewrites the prompt for TTS-friendly output
2. `get_initial_response()` — LLM answers the enhanced query (uses conversation history)
3. `generate_probing_questions()` — LLM generates 5 critical questions about the initial response
4. `stream_final_answer()` — **Generator**: streams a refined answer using `ollama stream=True`, yielding paragraphs split on `\n\n` as they arrive
5. `generate_tts_streaming()` — Consumes the paragraph generator; for each paragraph: Kokoro TTS → `apply_effects_to_array()` → `queue.put()` → `paplay` in daemon thread

`playback_worker(queue)` is a daemon thread that reads numpy arrays, writes to a temp WAV file, plays via `paplay` (PulseAudio CLI), then cleans up. `threading.Queue` connects TTS generation to playback so audio plays while the next paragraph is being generated.

`<think>` tags are stripped from all LLM output before TTS.

### In-Memory Effects

Audio never touches disk for playback. Kokoro outputs 24000 Hz float32 numpy arrays. `apply_effects_to_array(audio, 24000, chain_type)` in `voice_effects.py` applies a pedalboard chain in-memory. Optional archiving to disk is controlled by `config.save_audio`.

### Configuration (`voice_config.py` + `voice_config.json`)

`VoiceConfig` dataclass loaded from `voice_config.json`. Key fields:
- `voice` — Kokoro voice ID
- `accent` — `"a"` (American) or `"b"` (British)
- `ollama_model` — default model for all steps
- `enhancement_model`, `probing_model`, `synthesis_model` — per-step model overrides (fall back to `ollama_model`)
- `default_chain` — fallback pedalboard chain
- `use_smart_selection` — keyword-based auto chain selection
- `enable_effects` — toggle pedalboard processing
- `save_audio` — archive processed audio to `outputs/`

Hot-reload: type `reload` in the REPL to re-read `voice_config.json` without restarting.

### History (`history/`)

Auto-saved to `history/YYYYMMDD_HHMMSS.json` after each round. `--resume last` or `--resume <timestamp>` loads a prior session at startup. The `clear` command starts a new history file.

### Voice Effects (`voice_effects.py`)

17 named `VoiceChain` types defined in `_CHAIN_FACTORIES` dict, lazy-initialised on first use via `get_chain()`. Two APIs:
- `apply_effects_to_array(audio, samplerate, chain_type)` — in-memory numpy processing (used by streaming pipeline)
- `apply_voice_effects(input_file, chain_type)` — file-based processing (legacy)
- `analyze_content_for_chain(text)` — keyword matching to auto-select chain

### Web UI (`server.py` + `static/`)

FastAPI server providing a browser-based chat interface. REST endpoints for config, models, voices, chains, and history. WebSocket `/ws/chat` handles streaming chat — sends status updates, paragraphs, and base64 WAV audio chunks.

Frontend is split into ES modules:
- `static/index.html` — HTML structure only (no inline JS or CSS)
- `static/css/styles.css` — all CSS
- `static/js/app.js` — main app (WebSocket, message handling, init, global bindings)
- `static/js/audio-player.js` — `AudioPlayer` class, `ensureAudioCtx()`
- `static/js/speed-reader.js` — `SpeedReader` class (RSVP with ORP)
- `static/js/settings.js` — settings panel, effects editor, providers, sessions
- `static/js/ui.js` — shared UI helpers (`setStatus`, `addMessage`, `scrollToBottom`)
- `static/js/markdown.js` — lightweight markdown-to-HTML renderer for chat messages

**Chat rendering:** Assistant messages use lightweight markdown rendering (paragraphs, bold, italic, inline code, code blocks, lists, headings). HTML is escaped before processing to prevent XSS.

**Keyboard shortcuts:** Space (play/pause), Left/Right arrows (skip 5s), Escape (close settings/speed reader), R (toggle speed reader). Shortcuts are disabled when input is focused or settings panel is open.

**Error recovery:** WebSocket disconnect during streaming preserves partial results and auto-reconnects. TTS failures for individual paragraphs are skipped (logged to console) rather than stopping the entire response.

**Conversation modes:** The client sends `{ query, mode }` where `mode` is `"deep"` (5-step pipeline) or `"quick"` (direct LLM stream). Quick mode uses `get_provider(cfg.provider).chat(stream=True)` with the same TTS/effects processing and producer-consumer threading pattern.

**Audio system:** The `AudioPlayer` class handles both streaming auto-play and full playback controls. During streaming, `appendChunk()` decodes and schedules each chunk via `AudioBufferSourceNode` with precise `scheduledEnd` timing. Pausing stops all scheduled sources; resuming rebuilds from the concatenated buffer at the paused offset. After `finalize()`, seek/skip/paragraph-nav use a single concatenated buffer. No separate auto-play queue — `AudioPlayer` is the sole audio path.

### LLM Providers (`llm_providers.py`)

Multi-provider abstraction with lazy SDK imports. `LLMProvider` base class with `chat()` and `list_models()` methods. Concrete implementations:
- `OllamaProvider` — local Ollama (default, always available)
- `OpenAICompatibleProvider` — OpenAI, Groq, Together, Mistral (any OpenAI-compatible API)
- `AnthropicProvider` — Claude (extracts system messages per Anthropic format)
- `GeminiProvider` — Google Gemini (converts message format to Gemini chat history)

Provider registry (`_provider_cache`) caches instances. `get_provider(name)` resolves config from `BUILTIN_PROVIDERS` or user-defined entries in `voice_config.json` `provider_configs` field, reads API key from the environment variable specified in `api_key_env`, and instantiates the correct class. SDKs are imported only when a provider is first used.

Configuration flow: `voice_config.json` has `default_provider` (global) plus `enhancement_provider`, `probing_provider`, `synthesis_provider` (per-step overrides). The pipeline and server read these to call `get_provider()` for each step.

### Effects Schema (`effects_schema.py`)

Schema system for serialising and building pedalboard effect chains. `EFFECT_REGISTRY` maps effect type names to their pedalboard class and parameter metadata (min/max/step/default). Key functions:
- `get_effect_schema()` — returns all effect types with parameter metadata (used by UI to render sliders)
- `serialize_chain(chain_name)` — converts a named preset chain to a list of JSON-friendly descriptors
- `build_chain(descriptors)` — reconstructs a `Pedalboard` from descriptors
- `build_chain_and_apply(descriptors, audio, sr)` — builds and applies in one call

Supports `Mix` (parallel chains) via recursive serialisation/deserialisation. Roundtrip fidelity: `build_chain(serialize_chain(name))` produces an equivalent chain.

### Legacy Files (`archive/`)

Moved to `archive/` directory:
- `archive/effects.py` — standalone parallel effects script
- `archive/robot_effect.py` — standalone stereo robot effect script
- `archive/ollama_chat.py` — simpler single-step chat mode

## Key Dependencies

- `kokoro` — Kokoro-82M TTS model from HuggingFace (`hexgrad/Kokoro-82M`)
- `ollama` — local Ollama API client (requires Ollama server running)
- `pedalboard` — Spotify's audio effects library
- `soundfile` — WAV file I/O (used for `save_audio` archiving and paplay temp files)
- `espeak-ng` — system package required by `phonemizer` (Kokoro dependency)
- `paplay` — PulseAudio CLI for audio playback in CLI mode (system package: `pulseaudio-utils`)
- `fastapi` + `uvicorn` — web server for browser UI

## Output Structure

```
outputs/<TIMESTRING>/      ← created at startup, only populated when save_audio=True
history/<TIMESTRING>.json  ← auto-saved after each round (gitignored)
```
