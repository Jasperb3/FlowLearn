# Kokoro Learning Tool — Development Plan

## Project Context

Kokoro is a voice-enabled AI learning tool that combines LLM responses with Kokoro TTS for multi-channel learning (audio + visual). It runs locally on WSL/Linux, uses Ollama as the primary LLM provider with optional Anthropic cloud support, and serves a browser UI via FastAPI + WebSocket.

The app has two conversation modes:
- **Deep mode**: 5-step pipeline (prompt enhancement → initial response → probing questions → synthesised answer → TTS)
- **Quick mode**: Direct LLM stream → TTS

**Target environment**: WSL2/Linux, local use only. Python 3.12, Kokoro-82M TTS, pedalboard audio effects.

---

## Phase 1: Fix Audio Playback

**Priority**: CRITICAL — must be fixed before any other work.

### Problem

During streaming, each audio chunk creates a separate `AudioBufferSourceNode` via `_scheduleBuffer()`. Only the *last* source is tracked in `this.currentSource`. When the user pauses, earlier scheduled sources that haven't finished keep playing because they aren't tracked or stopped. This creates an uncontrollable "ghost" audio stream alongside the controllable one.

Additionally, the pause/resume flow during streaming is fragile: `_scheduleBuffer` creates sources that auto-play at `scheduledEnd` time, but pausing only stops `currentSource`, leaving earlier sources playing.

### Solution: Single-Buffer Architecture

Replace the multi-source scheduling approach with a single growing buffer. During streaming, maintain one `Float32Array` accumulator. All playback goes through a single `AudioBufferSourceNode` rebuilt from the accumulator whenever state changes.

### Implementation Steps

1. **Replace `decodedBuffers[]` with a single `Float32Array` accumulator**
   - Add `this.pcmData = new Float32Array(0)` and `this.sampleRate = 24000`
   - On each decoded chunk, create a new `Float32Array` of `pcmData.length + newData.length`, copy both in
   - Track paragraph boundaries as sample offsets, not durations

2. **Remove `_scheduleBuffer()` and `pendingBuffers` entirely**
   - Delete the `_scheduleBuffer` method
   - Delete `this.pendingBuffers` array
   - Delete the `scheduledEnd` tracking

3. **Add `_rebuildAndPlay(offsetSeconds)` method**
   - Stop any existing `currentSource` (with `onended = null` first to prevent callbacks)
   - Create a new `AudioBuffer` from the current `pcmData` accumulator
   - Create one `AudioBufferSourceNode`, connect to `gainNode`
   - Set `playbackRate.value = this.playbackRate`
   - Call `source.start(0, offsetSeconds)` to begin from the offset
   - Track `startTime = audioCtx.currentTime` and `startOffset = offsetSeconds`
   - Set `source.onended` to handle natural completion

4. **Refactor `appendChunk(base64wav)`**
   - Decode base64 → `ArrayBuffer` → `decodeAudioData` → get `Float32Array` from channel 0
   - Append to `this.pcmData` accumulator
   - Update `this.totalDuration` from `pcmData.length / sampleRate`
   - Record paragraph boundary
   - If currently playing (not paused): calculate current offset via `_getCurrentTime()`, call `_rebuildAndPlay(currentOffset)` — this seamlessly continues with the new data appended
   - If paused or not yet started: just update duration display, don't play
   - **Auto-play on first chunk**: if this is the first chunk and `!this.paused`, call `_rebuildAndPlay(0)`

5. **Simplify all control methods**
   - `play()`: call `_rebuildAndPlay(this.startOffset)`, set `isPlaying = true`, `paused = false`
   - `pause()`: record `startOffset = _getCurrentTime()`, stop source, set `isPlaying = false`, `paused = true`
   - `toggle()`: if playing → pause, else → play
   - `seek(seconds)`: clamp to `[0, totalDuration]`, set `startOffset = seconds`, if was playing → `_rebuildAndPlay(seconds)`
   - `skipForward/Back`, `nextParagraph`, `prevParagraph`: use `seek()` — already correct
   - `setSpeed(rate)`: if playing, seek to current time (which rebuilds with new rate)

6. **Remove streaming vs finalised distinction**
   - Remove `this.streaming` and `this.finalized` flags
   - `finalize()` just updates the time display — no behaviour change needed
   - The same playback mechanism works identically during and after streaming

7. **Handle `_getCurrentTime()` correctly**
   - If not playing: return `this.startOffset`
   - If playing: `return Math.min(this.startOffset + (audioCtx.currentTime - this.startTime) * this.playbackRate, this.totalDuration)`

### Acceptance Criteria

- [ ] Audio auto-plays during streaming (first chunk starts playback)
- [ ] Pressing pause stops ALL audio immediately — no ghost streams
- [ ] Pressing play resumes from the paused position
- [ ] New chunks arriving while paused do NOT start playback
- [ ] New chunks arriving while playing seamlessly extend the audio
- [ ] Seek bar works during streaming and after completion
- [ ] Paragraph navigation works during streaming and after completion
- [ ] Speed changes take effect immediately
- [ ] Volume changes take effect immediately
- [ ] No audio plays when the page first loads (before any query)
- [ ] Only ONE `AudioBufferSourceNode` exists at any time

### Files Modified

- `static/index.html` — `AudioPlayer` class (JS section)

---

## Phase 2: Speed Reading Display (RSVP with ORP)

### Concept

Rapid Serial Visual Presentation (RSVP) with Optimal Recognition Point (ORP) highlighting. Words display one at a time in a large, dark-background panel, synchronised to audio playback. The ORP character (roughly 1/3 into each word) is highlighted in a contrasting colour (red/orange), helping the eye fixate instantly.

### Design

```
┌─────────────────────────────────────────────┐
│                                             │
│                                             │
│            pho  TO  synthesis               │
│                 ^^                           │
│              (ORP highlighted)              │
│                                             │
│                                             │
└─────────────────────────────────────────────┘
```

- **Background**: Pure black (`#000000`)
- **Text colour**: White (`#FFFFFF`)
- **ORP character colour**: `#e94560` (matching the app's accent)
- **Font**: Monospace, large (3-5rem)
- **ORP alignment**: The ORP character is always positioned at a fixed horizontal point (centre of the panel), with the rest of the word arranged around it
- **Guide markers**: Small vertical lines or a notch above and below the ORP position, always visible

### ORP Calculation

The ORP (Optimal Recognition Point) is the character the eye should fixate on:

```javascript
function getORPIndex(word) {
  const len = word.length;
  if (len <= 1) return 0;
  if (len <= 3) return 0;     // 2-3 char: first char
  if (len <= 5) return 1;     // 4-5 char: second char
  if (len <= 9) return 2;     // 6-9 char: third char
  if (len <= 13) return 3;    // 10-13 char: fourth char
  return 4;                   // 14+ char: fifth char
}
```

### Word Timing Synchronisation

Each paragraph arrives with its audio chunk. The timing approach:

1. When a paragraph arrives, tokenise it into words
2. Calculate the audio duration for that paragraph (from `paragraphBoundaries`)
3. Distribute words across the paragraph's duration using weighted timing:
   - Base time per word = `paragraphDuration / wordCount`
   - Adjust per word: longer words get slightly more time, punctuation-ending words get a pause multiplier
4. Build a timeline: `[{ word, startTime, endTime, orpIndex }, ...]` where times are absolute (relative to total audio start)
5. On each `requestAnimationFrame`, check `audioPlayer._getCurrentTime()` against the timeline and display the current word

### Implementation Steps

1. **Add a `SpeedReader` class in the JS**
   - Manages its own DOM element (the display panel)
   - Receives paragraph text + audio timing data
   - Builds word timeline
   - Syncs to `AudioPlayer` via polling `_getCurrentTime()`

2. **Add the display panel to the HTML**
   - A toggleable overlay/panel that sits above the chat area
   - Toggle button in the header: "Speed Read" / eye icon
   - When active, it takes visual focus but chat still scrolls beneath
   - Dark background, centred word display with ORP guides

3. **Wire paragraph data to SpeedReader**
   - In `handleMessage()` for `'paragraph'` type, pass the text to `SpeedReader`
   - In `handleMessage()` for `'audio'` type, pass timing info
   - `SpeedReader` accumulates a full word timeline as paragraphs arrive

4. **Sync loop**
   - `requestAnimationFrame` loop checks `audioPlayer._getCurrentTime()`
   - Finds the current word in the timeline
   - Renders the word with ORP highlighting:
     - Characters before ORP: left-aligned from centre
     - ORP character: at centre, highlighted colour
     - Characters after ORP: right-aligned from centre

5. **Controls integration**
   - Speed reader follows audio state: if audio is paused, word display freezes
   - If audio is seeked, word display jumps to match
   - Speed changes affect both audio and word display simultaneously
   - No independent WPM control needed — it's always synced to audio

6. **Paragraph context line** (optional enhancement)
   - Below the main word display, show the current sentence in small grey text with the current word highlighted, giving context

### Acceptance Criteria

- [ ] Toggle button shows/hides the speed reading panel
- [ ] Words display one at a time, synchronised to audio playback
- [ ] ORP character is highlighted and positioned at a fixed centre point
- [ ] Display pauses when audio is paused
- [ ] Display jumps correctly when audio is seeked
- [ ] Display works correctly with speed changes (0.5x to 2x)
- [ ] Works during streaming (new paragraphs extend the timeline)
- [ ] Works on replay after streaming completes
- [ ] Dark background, high contrast, easy on the eyes
- [ ] Panel can be dismissed to return to normal chat view

### Files Modified

- `static/index.html` — new `SpeedReader` class, toggle button, CSS

---

## Phase 3: Frontend Restructure

### Problem

`static/index.html` is ~40KB with inline CSS (~200 lines), inline JS (~700 lines including AudioPlayer, SpeedReader, settings, WebSocket handling, effects editor). This makes it difficult to work on individual features and creates merge conflicts.

### Solution

Split into separate files, all served from `/static/`:

```
static/
  index.html          ← Minimal HTML structure only
  css/
    styles.css        ← All CSS
  js/
    app.js            ← Main app (WebSocket, message handling, DOM helpers)
    audio-player.js   ← AudioPlayer class
    speed-reader.js   ← SpeedReader class
    settings.js       ← Settings panel, effects editor, config API calls
```

### Implementation Steps

1. **Extract CSS** into `static/css/styles.css`
   - Move all `<style>` content
   - Update `index.html` with `<link rel="stylesheet" href="/static/css/styles.css">`

2. **Extract AudioPlayer** into `static/js/audio-player.js`
   - Export the `AudioPlayer` class
   - Export `ensureAudioCtx()` helper
   - Use ES modules (`export class AudioPlayer { ... }`)

3. **Extract SpeedReader** into `static/js/speed-reader.js`
   - Export the `SpeedReader` class

4. **Extract settings/effects** into `static/js/settings.js`
   - All settings panel functions: `toggleSettings`, `updateSetting`, `loadSettings`, `loadProviders`, etc.
   - Effects editor functions: `loadEffectsSchema`, `renderEffectsChain`, `previewEffects`, etc.

5. **Create main app** as `static/js/app.js`
   - WebSocket connection and message handling
   - `sendMessage()`, `addMessage()`, `handleMessage()`
   - Import from other modules
   - `<script type="module" src="/static/js/app.js">` in HTML

6. **Update `server.py`** — no changes needed, `StaticFiles` already serves the directory recursively

### Acceptance Criteria

- [ ] All functionality works identically after the split
- [ ] Each JS file is self-contained with clear imports/exports
- [ ] CSS is in one file with logical section comments
- [ ] `index.html` is under 100 lines (just HTML structure)
- [ ] No inline `<script>` or `<style>` blocks remain

### Files Modified

- `static/index.html` — stripped to HTML only
- `static/css/styles.css` — new
- `static/js/app.js` — new
- `static/js/audio-player.js` — new
- `static/js/speed-reader.js` — new
- `static/js/settings.js` — new

---

## Phase 4: Python Backend Cleanup

### 4a. Unify Function Signatures

**Problem**: `enhance_user_query()`, `get_initial_response()`, `generate_probing_questions()`, and `stream_final_answer()` in `ollama_discussion.py` have inconsistent signatures. Some accept `(query, model)`, others `(query, history, model)`. The server adds `provider` parameters that the CLI doesn't use. The CLI still uses `from ollama import chat` directly while the server uses `get_provider(name).chat()`.

**Solution**: Make all pipeline functions use the provider abstraction consistently:

```python
def enhance_user_query(user_query: str, model: str, provider: str = "ollama") -> str:
def get_initial_response(enhanced_query: str, history: list, model: str, provider: str = "ollama") -> str:
def generate_probing_questions(initial_response: str, user_input: str, model: str, provider: str = "ollama") -> str:
def stream_final_answer(enhanced_query: str, initial_response: str, probing_questions: str, model: str, provider: str = "ollama"):
```

The CLI `main()` loop already resolves model/provider from config — it just needs to pass `provider` through.

### 4b. Deduplicate Server WebSocket Handler

**Problem**: The `websocket_chat()` function in `server.py` has nearly identical code blocks for "quick" and "deep" modes — same TTS consumer pattern, same result queue processing, same audio encoding. It's ~350 lines that should be ~200.

**Solution**: Extract shared patterns:

```python
async def _stream_tts_to_ws(ws, paragraph_generator, cfg, session_messages, query, session_ts):
    """Shared streaming logic for both quick and deep modes."""
    # ... TTS consumer, result queue, WebSocket send loop
```

Both quick and deep modes call this with their respective paragraph generators.

### 4c. Repo Hygiene

- Remove `__pycache__/` from the repo and add to `.gitignore`
- Add `history/`, `outputs/`, `voice_config.json` to `.gitignore` if not already
- Ensure `requirements.txt` includes `fastapi`, `uvicorn`, `soundfile`, `numpy`

### Acceptance Criteria

- [ ] All pipeline functions accept `provider` parameter with `"ollama"` default
- [ ] CLI and server use the same function signatures
- [ ] Server WebSocket handler has no duplicated TTS/streaming logic
- [ ] `__pycache__` removed from repo
- [ ] `.gitignore` covers generated directories

### Files Modified

- `ollama_discussion.py` — unified signatures, provider support in CLI
- `server.py` — deduplicated WebSocket handler
- `.gitignore` — additions

---

## Phase 5: UI/UX Polish

### 5a. Chat Text Rendering

**Current**: `white-space: pre-wrap` on plain text. No formatting.

**Improvement**: Light markdown rendering for the chat display (not for TTS — keep TTS plain text). Use a lightweight markdown-to-HTML converter or manual regex for:
- Paragraph spacing
- Basic emphasis (if asterisks slip through despite `remove_hashes_and_stars`)
- Numbered and bulleted lists
- Clean typography

### 5b. Responsive Layout

- Test and fix layout at different viewport sizes
- Ensure settings panel works on narrower screens
- Make the speed reading panel responsive

### 5c. Loading States

- Show a proper loading indicator during the deep pipeline steps (currently just status text)
- Add a subtle animation to the status indicator
- Show estimated time based on historical response times

### 5d. Keyboard Shortcuts

- `Space`: Play/pause audio
- `←`/`→`: Skip back/forward 5s
- `Ctrl+Enter`: Send message (in addition to Enter)
- `Escape`: Close settings panel
- `R`: Toggle speed reading panel

### 5e. Error Recovery

- If WebSocket disconnects during streaming, show partial results and offer retry
- If TTS fails for a paragraph, skip to next paragraph rather than stopping entirely
- Show clear error messages for common failures (Ollama not running, model not found)

### Acceptance Criteria

- [ ] Chat messages render with basic formatting
- [ ] Layout works at 1024px, 1280px, and 1920px widths
- [ ] Pipeline steps show animated loading states
- [ ] Keyboard shortcuts work as documented
- [ ] Partial results preserved on WebSocket disconnect

---

## Future Features (Out of Scope for Now)

These are documented for future planning but NOT part of the current development phases:

1. **Socratic mode** — LLM asks the user questions to test understanding, then explains what they got wrong
2. **Key points extraction** — after full response, extract 3-5 key takeaways as a collapsible sidebar
3. **Spaced repetition** — generate Anki-compatible flashcards from learning sessions
4. **Topic graph** — visualise learned topics and their connections across sessions
5. **Image generation** — optional concept illustrations via DALL-E or Stable Diffusion
6. **Session summaries** — end-of-session recap saved as a "revision podcast"
7. **Difficulty adaptation** — auto-adjust explanation depth based on follow-up patterns
8. **Source citations** — synthesis prompt includes references for factual verification
9. **Voice input** — Whisper-based speech-to-text for hands-free learning
10. **Mobile PWA** — progressive web app for tablet/phone use

---

## Development Notes

### For Claude Code

- **Branch**: Work on `dev`
- **Test**: Run `python -m pytest tests/ -v` after changes
- **Server**: `python server.py` starts on `http://localhost:8000`
- **CLI**: `python ollama_discussion.py` for terminal mode
- **TTS dependency**: Requires `espeak-ng` system package and Kokoro model from HuggingFace
- **Audio**: Web UI uses Web Audio API (no system audio dependencies). CLI uses `paplay` (PulseAudio)

### Key Architecture Decisions

- **Single-buffer audio**: Phase 1 moves to a single `Float32Array` accumulator. This is simpler and more reliable than scheduling multiple `AudioBufferSourceNode`s
- **Sync over independence**: The speed reader is ALWAYS synced to audio — no independent WPM control. This is a deliberate choice: the learning value comes from hearing AND seeing simultaneously, not from reading ahead of audio
- **ES modules**: Phase 3 uses native ES modules (`import`/`export`) — no build step needed. Supported in all modern browsers
- **Provider abstraction**: All LLM calls go through `get_provider(name).chat()` — never call `ollama.chat()` directly in new code
