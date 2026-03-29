# Development Plan v2 — Phase 2

**Date**: March 2026
**Branch**: `dev`
**Repo**: Jasperb3/kokoro (pending rename — see Issue 8)

This plan supersedes the previous DEVELOPMENT_PLAN.md. The frontend restructure and backend cleanup from Phase 1 are complete. This plan addresses the current bugs and next feature set.

---

## Issue 1: Audio Not Playing (CRITICAL)

### Problem

Audio appears to play (UI shows playing state, time progresses, seek bar moves) but no sound comes from speakers. Other browser tabs play audio fine, confirming this is an application bug.

### Root Cause Analysis

Looking at `audio-player.js`, the single-buffer architecture was implemented correctly but there is a likely issue with `AudioContext` state management on WSL2. The `ensureAudioCtx()` function creates the context and calls `resume()` if suspended, but on many browsers the `AudioContext` starts suspended and **must be resumed inside a user gesture handler** (click, keydown, etc.). The current code calls `ensureAudioCtx()` from within `appendChunk()`, which is called from the WebSocket message handler — this is NOT a user gesture, so the browser may silently refuse to resume the context.

Additionally, the `gainNode` is initialised with `value = vol` where `vol` comes from the volume slider's value (`80 / 100 = 0.8`), but this happens inside the `decodeAudioData` callback which is asynchronous — by the time it runs, the context may still be suspended.

### Fix

1. **Resume AudioContext on user interaction**: Add a click/keydown listener that calls `ensureAudioCtx()` on the document, ensuring the context is resumed by a user gesture BEFORE any audio data arrives. The best place is when the user clicks "Send" — call `ensureAudioCtx()` in `sendMessage()` before sending the WebSocket message.

2. **Add explicit AudioContext state checking**: In `_playFromOffset()`, after calling `ensureAudioCtx()`, check `audioCtx.state` and if it's still `'suspended'`, attach a one-time `statechange` listener and retry once resumed.

3. **Add debug logging**: Temporarily add `console.log` calls in `_playFromOffset()` to log `audioCtx.state`, `audioCtx.destination.channelCount`, `gainNode.gain.value`, `buffer.duration`, and `source.playbackRate.value` so we can diagnose any remaining issues.

4. **Verify gain node connection**: Ensure the gain node's `connect(ctx.destination)` is called after the context is confirmed running, not during a potentially suspended state.

5. **Ensure AudioContext sample rate matches**: The Kokoro TTS outputs 24000 Hz audio. When `AudioContext` is created without specifying a sample rate, it defaults to the system's (typically 44100 or 48000). The `decodeAudioData` should handle resampling, but verify the `createBuffer` call in `_playFromOffset` uses `this.sampleRate` (which is set from the decoded buffer's sample rate, not hardcoded 24000).

### Implementation

In `static/js/app.js`, modify `sendMessage()`:
```javascript
function sendMessage() {
  // ... existing validation ...
  ensureAudioCtx();  // Resume AudioContext via user gesture (click on Send button)
  // ... rest of function ...
}
```

In `static/js/audio-player.js`, add to `_playFromOffset()`:
```javascript
_playFromOffset(offset) {
  const ctx = ensureAudioCtx();
  if (ctx.state === 'suspended') {
    ctx.resume().then(() => this._playFromOffset(offset));
    return;
  }
  // ... rest of existing code ...
}
```

Also ensure keyboard shortcut handlers (Space for play/pause) call `ensureAudioCtx()`.

### Acceptance Criteria

- [ ] Audio plays from speakers when a response arrives
- [ ] AudioContext is resumed via user gesture before first audio chunk
- [ ] Volume slider controls actual output volume
- [ ] Debug logging confirms buffer duration and context state are correct
- [ ] Works on Chrome and Firefox on WSL2

### Files Modified

- `static/js/app.js` — call `ensureAudioCtx()` in user gesture handlers
- `static/js/audio-player.js` — add context state checking, debug logging

---

## Issue 2: Speed Reading Must Follow Playback Speed

### Problem

When audio playback speed changes (0.5x, 1.5x, 2x etc.), the speed reader does not adjust its word display timing accordingly.

### Root Cause

The `SpeedReader` syncs to `audioPlayer._getCurrentTime()` which already accounts for playback rate. However, the word timeline is built from paragraph audio durations which are the *natural* durations (at 1x speed). Since `_getCurrentTime()` returns the position in the *original* audio timeline (not wall-clock time), the speed reader SHOULD already be correct — it reads the audio position, which advances faster at 2x.

**The actual issue** is that the speed reader's `_ensureTimeline()` uses the raw paragraph boundaries from `audioPlayer.paragraphBoundaries`, which are in seconds of the original audio. When playback is at 2x, `_getCurrentTime()` returns values that traverse this timeline 2x faster in wall-clock time, so words do appear faster. But the timeline itself is correct.

**If the display is visually wrong**, the issue is likely that the animation frame update isn't frequent enough to keep up at high speeds, or there's a mismatch in how boundaries are accumulated. Verify the timing looks correct and if it doesn't, add interpolation to ensure smooth word transitions at high speeds.

### Fix

1. Verify that `_getCurrentTime()` at 2x speed produces values that move through the timeline at 2x wall-clock speed — it should already.
2. If word changes feel jumpy at high speed, use finer-grained animation loop timing.
3. Add a visual WPM indicator in the speed reader panel that shows the effective WPM based on current playback rate.

### Acceptance Criteria

- [ ] At 2x speed, words display twice as fast as at 1x
- [ ] At 0.5x speed, words display at half speed
- [ ] WPM indicator shows effective reading speed
- [ ] Changing speed mid-playback immediately adjusts word display rate

### Files Modified

- `static/js/speed-reader.js` — verify/fix sync, add WPM display

---

## Issue 3: Playback Controls in Speed Reading Mode

### Problem

When the speed reader panel is open, users have no access to playback controls (pause, rewind, skip, speed, volume). They must close the speed reader to reach the audio player controls.

### Fix

Add a compact playback control bar inside the speed reader panel. This should include all the same controls as the main audio player: play/pause, skip back/forward 5s, paragraph navigation, speed selector, volume, and seek bar.

### Implementation

1. Add a control bar element to the speed reader panel in `index.html` (below the word display, above the context line)
2. When the speed reader is activated and has an `audioPlayer` reference, wire the controls to the same `audioPlayer` instance
3. Style the controls to match the dark speed-reader aesthetic
4. The controls should be a separate DOM structure from the main audio player's controls — both sets reference the same `AudioPlayer` instance

### Acceptance Criteria

- [ ] Play/pause, skip, paragraph nav, speed, volume all accessible in speed reader view
- [ ] Controls drive the same AudioPlayer instance as the main player
- [ ] Seek bar updates in real-time during playback
- [ ] Controls are visually consistent with speed reader's dark theme

### Files Modified

- `static/index.html` — add control bar to speed reader panel
- `static/js/app.js` — wire speed reader controls to AudioPlayer
- `static/css/styles.css` — style speed reader controls

---

## Issue 4: Floating Playback Controls in Chat View

### Problem

In normal (non-speed-reading) mode, the audio player is appended to the bottom of the assistant message. For long responses, users must scroll down to access controls while reading the text above.

### Fix

Make the audio player sticky/floating on the right side of the viewport when the user is viewing a message with audio. The player should be a compact vertical strip or small fixed panel.

### Implementation

1. When an assistant message with audio is the "active" message, create or reposition a floating player panel at `position: fixed` on the right side of the viewport
2. The floating player should contain: play/pause button, time display, seek bar (vertical or horizontal), speed selector, volume slider, paragraph skip buttons
3. When the user scrolls past the message, or a new message starts, the floating player follows the active audio
4. On narrow viewports (< 768px), fall back to a bottom-fixed bar instead of side-fixed

### Design

```
+--------------------------------------+  +-----+
| Assistant response text that can be  |  | P/S |
| very long and requires scrolling     |  |-----|
| through multiple paragraphs of       |  |0:45 |
| detailed information about the       |  |/3:20|
| topic the user asked about...        |  |-----|
|                                      |  | [==]| <- vertical seek
|                                      |  |-----|
|                                      |  | 1x  |
|                                      |  |-----|
|                                      |  | Vol |
+--------------------------------------+  +-----+
```

### Acceptance Criteria

- [ ] Playback controls always visible while reading a long response
- [ ] Controls are compact and don't obscure content
- [ ] Controls disappear when no audio is active
- [ ] Responsive: side-panel on desktop, bottom-bar on mobile

### Files Modified

- `static/js/app.js` — floating player logic
- `static/js/audio-player.js` — support for external control binding
- `static/css/styles.css` — floating player styles
- `static/index.html` — floating player container element

---

## Issue 5: View Pipeline Building Steps

### Problem

In Deep mode, intermediate outputs (enhanced query, initial response, probing questions) are generated but only shown in the terminal. Users want the option to view these in the browser.

### Fix

1. **Server changes**: Send the intermediate outputs via WebSocket as new message types
2. **Client changes**: Receive these messages and store them. Display them in collapsible/expandable sections above the final response, hidden by default
3. **UI**: Each step gets a small header bar (e.g. "Step 1: Enhanced Query >") that can be clicked to expand/collapse the content

### Implementation

**Server (`server.py`)**: After each deep mode step completes, send the output to the client:
```python
await ws.send_json({"type": "step_output", "step": 1, "label": "Enhanced Query", "text": enhanced_query})
await ws.send_json({"type": "step_output", "step": 2, "label": "Initial Response", "text": initial_response})
await ws.send_json({"type": "step_output", "step": 3, "label": "Probing Questions", "text": probing_questions})
```

**Client (`app.js`)**: Handle `step_output` messages by appending collapsible sections to the chat area above the streaming response.

### Acceptance Criteria

- [ ] Enhanced query, initial response, and probing questions visible in browser
- [ ] Hidden by default, expanded on click
- [ ] Visually distinct from the final response (muted colour, smaller text)
- [ ] Only shown in Deep mode (not Quick mode)
- [ ] Each section clearly labelled with step number and name

### Files Modified

- `server.py` — send step outputs via WebSocket
- `static/js/app.js` — handle `step_output` message type
- `static/css/styles.css` — collapsible step output styles

---

## Issue 6: Better Audio-Text Synchronisation

### Problem

Word display timing is approximate — based on proportional distribution of words across a paragraph's audio duration, weighted by word length. This doesn't perfectly match when the TTS actually speaks each word.

### Ideal Solution (Future)

The best sync would require word-level timestamps from the TTS engine. Kokoro TTS (via the `KPipeline`) does not currently expose per-word timestamps. If it did, we could build a precise timeline.

### Practical Improvement (Now)

1. **Use phoneme-aware weighting**: Instead of simple character length, estimate spoken duration using syllable counts. English syllable estimation: count vowel groups (`[aeiouyAEIOUY]+`), with minimum 1 per word. More syllables = proportionally more time.

2. **Add punctuation pauses**: The current code adds weight for sentence-ending punctuation, but should also add pauses for: commas (short pause), semicolons and colons (medium pause), paragraph boundaries (long pause).

3. **Dynamic recalibration**: Track the actual audio position vs. expected word position. If they drift apart, smoothly adjust upcoming word timings to re-sync. This is similar to how subtitle sync works — maintain a running offset correction.

4. **Spritz-style dynamic delays**: Based on research, Spritz adjusts display time per word based on: word length (longer = more time), sentence position (first word of sentence gets extra time), punctuation (sentence-enders get ~1.5x delay), and word complexity.

### Implementation

Replace the weight calculation in `speed-reader.js` `_ensureTimeline()` with:

```javascript
function estimateSyllables(word) {
  const clean = word.replace(/[^a-zA-Z]/g, '');
  if (clean.length <= 2) return 1;
  const vowelGroups = clean.match(/[aeiouy]+/gi);
  let count = vowelGroups ? vowelGroups.length : 1;
  // Subtract silent e at end
  if (/e$/i.test(clean) && count > 1) count--;
  return Math.max(1, count);
}

// Weight per word:
// base = syllable count
// + 0.4 if ends with . ! ?
// + 0.2 if ends with , ; :
// + 0.3 if first word of sentence
```

### Acceptance Criteria

- [ ] Words feel more naturally timed to when they're actually spoken
- [ ] Punctuation creates visible pauses in the display
- [ ] Long words display longer than short words
- [ ] Sync doesn't drift significantly over a 3+ minute response

### Files Modified

- `static/js/speed-reader.js` — improved timing algorithm

---

## Issue 7: Perfect ORP Highlighting

### Problem

The ORP (Optimal Recognition Point) highlighted letter is sometimes off — particularly for short words or words with unusual patterns.

### Research Findings

Based on research into Spritz (the original ORP system), other RSVP readers (FastReadi, easyreads, Fovea), and open-source implementations:

The industry-standard ORP calculation, originally developed by Spritz, positions the focal point slightly left of centre. The key insight is that word recognition starts at a point between the beginning and middle of the word — roughly the first third. The Spritz system uses a lookup table rather than a formula:

| Word length | ORP position (0-indexed) |
|------------|-------------------------|
| 1          | 0                       |
| 2-3        | 1 (second character)    |
| 4-5        | 1                       |
| 6-7        | 2                       |
| 8-9        | 2                       |
| 10-11      | 3                       |
| 12-13      | 3                       |
| 14+        | 4                       |

**Key difference from current code**: The current implementation returns position 0 for words of length 2-3. The Spritz/research standard uses position 1 (the second character) for words of length 2+. This is the main source of the "off" feeling — for common short words like "the", "and", "for", the ORP should be on the second character, not the first.

### Additional Best Practices

1. **Monospace font is essential**: Without monospace, the ORP position shifts visually between words. The current CSS should enforce `font-family: 'Courier New', 'Consolas', monospace` on the word display.

2. **Fixed-position pivot**: The ORP character must always appear at exactly the same horizontal position on screen. The word is positioned so the ORP character sits at a fixed column. Characters before ORP extend to the left, characters after extend to the right.

3. **Redicle guides**: Small visual markers (thin vertical lines or triangular notches) above and below the ORP position help the eye anchor. These should always be visible, even between words.

4. **Strip punctuation from ORP calculation**: Calculate ORP based on the alphabetic characters only. For a word like "world," (6 chars with comma), the ORP should be calculated on "world" (5 chars = position 1), not including the trailing punctuation.

### Fix

Replace `_getORPIndex()` in `speed-reader.js`:

```javascript
_getORPIndex(word) {
  // Strip trailing punctuation for length calculation
  const clean = word.replace(/[^a-zA-Z0-9]/g, '');
  const len = clean.length || word.length;
  
  if (len <= 1) return 0;
  if (len <= 5) return 1;
  if (len <= 9) return 2;
  if (len <= 13) return 3;
  return 4;
}
```

### Acceptance Criteria

- [ ] ORP feels correct for common words (the, and, for, with, about, through)
- [ ] ORP position is consistent — same screen position for every word
- [ ] Monospace font used for word display
- [ ] Guide markers (redicle) visible above and below ORP
- [ ] Trailing punctuation does not shift the ORP position

### Files Modified

- `static/js/speed-reader.js` — fixed ORP calculation
- `static/css/styles.css` — verify monospace font and redicle styling

---

## Issue 8: Rename Project and Repository

### Context

The name "Kokoro" refers to the TTS engine, not the learning tool itself. The project needs a name that reflects its purpose as a multi-channel learning tool.

### Name Suggestions

1. **MindDrip** — knowledge delivered steadily, drop by drop, through audio and visual
2. **Synapse** — the neural connection metaphor; where knowledge transfers
3. **FlowLearn** — learning in a flow state, with information flowing through audio + text
4. **CortexFeed** — feeding information directly to the brain's processing centre
5. **NeuralInk** — linking knowledge through multiple sensory channels (avoid confusion with Neuralink)
6. **SpeedMind** — fast learning through speed reading + audio
7. **BrainStream** — streaming knowledge through multiple channels

### Rename Plan

GitHub handles repository renames gracefully: when you rename a repository, all existing information, with the exception of project site URLs, is automatically redirected to the new name, including web traffic, git clone/fetch/push operations. These redirects persist indefinitely unless a same-named repo is created at the old location.

**Step 1: Rename on GitHub** (manual, done by you in Settings)
- Go to GitHub repo > Settings > Repository name > enter new name > click Rename
- All old URLs (`Jasperb3/kokoro`) will automatically redirect to the new name

**Step 2: Update local clone** (done by Claude Code)
```bash
cd /path/to/kokoro
git remote set-url origin git@github.com:Jasperb3/<new-name>.git
```

**Step 3: Update internal references** (done by Claude Code)
- Update all references to "Kokoro" in: `README.md`, `CLAUDE.md`, `DEVELOPMENT_PLAN.md`
- Update `<title>` in `static/index.html`
- Update `<h1>` in `static/index.html`
- Update `app = FastAPI(title=...)` in `server.py`
- Keep `_pipeline = KPipeline(...)` reference — that's the TTS engine name, not our project name
- Update any Python comments that reference the project name
- Rename the local directory if desired

**Step 4: Update folder name locally**
```bash
cd ..
mv kokoro <new-name>
cd <new-name>
```

### Acceptance Criteria

- [ ] Repo renamed on GitHub with working redirects
- [ ] Local clone points to new URL
- [ ] All UI elements show new name
- [ ] All documentation references updated
- [ ] TTS engine references (`KPipeline`, `kokoro` import) unchanged
- [ ] Application runs identically after rename

### Files Modified

- `static/index.html` — title and h1
- `server.py` — FastAPI title
- `README.md` — all project name references
- `CLAUDE.md` — all project name references
- `DEVELOPMENT_PLAN.md` — header

---

## Implementation Order

Execute these in order — each builds on the previous:

1. **Issue 1** (Audio fix) — nothing else works properly until audio plays
2. **Issue 7** (ORP fix) — quick fix, improves core experience
3. **Issue 6** (Timing improvement) — improves core experience alongside ORP
4. **Issue 2** (Speed reading follows playback speed) — verify/fix sync
5. **Issue 3** (Controls in speed reader) — essential UX
6. **Issue 4** (Floating controls in chat) — important UX
7. **Issue 5** (View pipeline steps) — feature addition
8. **Issue 8** (Rename) — do last, after all code changes are stable

---

## Development Notes for Claude Code

- **Branch**: `dev`
- **Server**: `python server.py` then open `http://localhost:8000`
- **Test**: `python -m pytest tests/ -v`
- **Key constraint**: This runs on WSL2 with audio via PulseAudio/WSLg. The Web Audio API in the browser is the audio path for the web UI — there's no PulseAudio involved in the browser.
- **AudioContext policy**: Modern browsers require AudioContext.resume() to be called from within a user gesture handler. This is the most likely cause of Issue 1.
- **TTS engine**: The `kokoro` Python package and `KPipeline` class are the TTS engine — these names stay regardless of project rename.
- **Provider abstraction**: All LLM calls should go through `get_provider(name).chat()`. The function signatures in `ollama_discussion.py` now accept `provider` parameters.
