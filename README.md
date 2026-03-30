# FlowLearn

A voice-enabled learning tool combining [Kokoro TTS](https://huggingface.co/hexgrad/Kokoro-82M) with local [Ollama](https://ollama.ai) LLMs. Each response goes through a 5-step quality pipeline — prompt enhancement, initial response, probing questions, streamed synthesised answer — then spoken aloud with configurable voice effects in real-time. Includes a speed reading display (RSVP with ORP) for simultaneous audio+visual learning in a flow state.

## Requirements

- Python 3.12
- [Ollama](https://ollama.ai) running locally (`ollama serve`)
- `espeak-ng` system package (for phonemisation)
- `pulseaudio-utils` system package (provides `paplay` for audio playback)

Install system dependencies (Ubuntu/Debian):
```bash
sudo apt install espeak-ng pulseaudio-utils
```

> **WSL2 note:** Audio playback uses PulseAudio via `paplay`. On WSL2, this
> works automatically through WSLg.

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Running

### Web UI (recommended)

```bash
python server.py
# Open http://localhost:8000 in your browser
```

The web UI provides a chat interface with real-time streaming text and audio playback, plus a settings panel to change model, voice, effects chain, and per-step model overrides — all without restarting. A **Quick/Deep mode toggle** next to the input lets you switch between the full 5-step pipeline and a direct LLM response for faster conversations.

### Terminal (CLI)

```bash
# Start a new session
python ollama_discussion.py

# Resume the most recent session
python ollama_discussion.py --resume last

# Resume a specific session by timestamp
python ollama_discussion.py --resume 20260327_143022
```

## REPL Commands

| Command | Description |
|---------|-------------|
| `clear` / `c` | Reset conversation history and start a new session |
| `config` | Show current voice configuration |
| `chains` | List all available voice effect chains |
| `reload` | Reload `voice_config.json` without restarting |
| `exit` / `quit` / `q` | Exit the program |

## Configuration

Edit `voice_config.json` (created automatically on first run):

```json
{
  "voice": "af_heart",
  "accent": "a",
  "ollama_model": "mistral-small3.2",
  "enhancement_model": "qwen2.5:3b",
  "probing_model": "qwen2.5:3b",
  "synthesis_model": null,
  "default_chain": "ai_assistant",
  "use_smart_selection": true,
  "enable_effects": true,
  "save_audio": false
}
```

| Field | Description |
|-------|-------------|
| `voice` | Kokoro voice ID (e.g. `af_heart`, `af_bella`, `bm_george`) |
| `accent` | `"a"` = American English, `"b"` = British English |
| `ollama_model` | Default Ollama model for all pipeline steps |
| `enhancement_model` | Override model for prompt enhancement (step 1) |
| `probing_model` | Override model for probing questions (step 3) |
| `synthesis_model` | Override model for final synthesis (step 4) |
| `default_chain` | Voice effects chain when smart selection is off |
| `use_smart_selection` | Auto-select chain based on response content |
| `enable_effects` | Apply pedalboard voice effects |
| `save_audio` | Archive processed audio segments to `outputs/` |
| `default_provider` | LLM provider name (`"ollama"`, `"openai"`, `"anthropic"`, `"gemini"`, `"groq"`) |
| `enhancement_provider` | Override provider for prompt enhancement (step 1) |
| `probing_provider` | Override provider for probing questions (step 3) |
| `synthesis_provider` | Override provider for final synthesis (step 4) |
| `provider_configs` | Custom provider definitions (see LLM Providers below) |

## LLM Providers

The default provider is **ollama** (local, no API key needed). You can optionally use cloud providers by installing their SDK and setting an API key:

| Provider | Install | API Key Env Var |
|----------|---------|-----------------|
| OpenAI | `pip install openai` | `OPENAI_API_KEY` |
| Anthropic | `pip install anthropic` | `ANTHROPIC_API_KEY` |
| Gemini | `pip install google-generativeai` | `GEMINI_API_KEY` |
| Groq | `pip install openai` | `GROQ_API_KEY` |

Set API keys as environment variables:
```bash
export OPENAI_API_KEY=sk-...
export ANTHROPIC_API_KEY=sk-ant-...
```

Each pipeline step can use a different provider. Set `default_provider` in `voice_config.json` to change the global default, or use `enhancement_provider`, `probing_provider`, and `synthesis_provider` for per-step overrides. The web UI settings panel also allows changing providers per step without restarting.

## Effects Editor

The web UI includes an effects editor for building custom voice effect chains:

- **Per-parameter editing** — adjust every knob (cutoff frequency, ratio, wet/dry mix, etc.) with sliders constrained to valid ranges
- **Load presets** — start from any built-in chain (e.g. `ai_assistant`, `broadcast`) as a baseline
- **Preview** — hear a sample with the current chain applied before committing
- **Save** — persist custom chains for use in the pipeline

## Audio Controls

Audio auto-plays as it streams in and can be paused/controlled at any time:

- **Play/pause** — pause streaming audio mid-playback, resume from where you left off
- **Seek** — click or drag the progress bar to jump anywhere in the audio
- **Skip 5 seconds** forward/back
- **Paragraph navigation** — jump between spoken paragraphs
- **Playback speed** — 0.5x to 2x
- **Volume control**

## Speed Reading Display (RSVP)

Click the **Speed Read** button in the header to toggle a full-screen Rapid Serial Visual Presentation (RSVP) display. Words appear one at a time, synchronised to the audio playback, with the **Optimal Recognition Point (ORP)** character highlighted in red to help your eye fixate instantly.

- **Toggle on/off** — click the "Speed Read" button or press `Escape` to close
- **Syncs to audio** — words advance with the audio; pausing audio freezes the display, seeking jumps to the correct word, speed changes apply instantly
- **Context sentence** — below the main word, the current sentence is shown in grey with the active word highlighted, so you never lose context
- **Works during streaming** — new paragraphs extend the word timeline as they arrive; works on replay too
- **ORP highlighting** — the fixation character (roughly 1/3 into each word) is highlighted, with the rest of the word arranged around it. This trains faster reading by reducing eye saccades

## Voice Chains

| Chain | Description |
|-------|-------------|
| `ai_assistant` | Clean, modern, friendly (default) |
| `broadcast` | Professional radio/podcast sound |
| `cinematic` | Dramatic, epic presence |
| `wise_mentor` | Deeper, warmer tone |
| `energetic` | Brighter, more present |
| `vintage_radio` | Nostalgic retro radio effect |
| `spatial` | 3D immersive sound |
| `robot` | Pitch-shifted robot voice |
| `psychedelic` | Heavy modulation and distortion |
| `dream_state` | Dreamy, floating, ethereal |
| `alien_voice` | Extraterrestrial communication |
| `kaleidoscope` | Shifting harmonic complexity |

## Pipeline

The web UI offers two conversation modes, toggled per-message via the **Quick/Deep** button:

### Deep Mode (default)

Each user message triggers a 5-step pipeline:

1. **Enhance** — LLM rewrites the prompt for TTS-friendly output
2. **Respond** — LLM generates an initial answer using conversation history
3. **Probe** — LLM generates 5 critical questions about the initial response
4. **Synthesise** — LLM streams a refined answer addressing the probing questions
5. **Speak** — Kokoro TTS renders paragraphs in real-time as they stream in

Steps 1–3 use `enhancement_model`/`ollama_model`/`probing_model` respectively. Step 4 uses `synthesis_model`. All fall back to `ollama_model` when not set.

### Quick Mode

Skips enhancement, initial response, and probing. The LLM streams a direct response with TTS — ideal for simple questions and faster conversations.

## Project Structure

```
server.py              ← web UI server (FastAPI + WebSocket)
static/index.html      ← browser chat interface
ollama_discussion.py   ← CLI entrypoint (5-step pipeline + REPL)
voice_effects.py       ← pedalboard voice chains (lazy-initialised)
voice_config.py        ← VoiceConfig dataclass + JSON manager
llm_providers.py       ← multi-provider LLM abstraction
effects_schema.py      ← effect serialisation and schema for UI
prompts.py             ← LLM prompt templates
voice_config.json      ← user configuration (auto-created)
history/               ← auto-saved conversation logs
outputs/               ← archived audio (when save_audio=True)
archive/               ← legacy files (ollama_chat, effects, robot_effect)
tests/                 ← pytest test suite
```

## History

Conversation history is saved automatically to `history/YYYYMMDD_HHMMSS.json` after each exchange. Use `--resume` to load a prior session.
