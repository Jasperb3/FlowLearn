let audioCtx = null;

export function ensureAudioCtx() {
  if (!audioCtx) {
    audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    console.log('[AudioCtx] Created, state:', audioCtx.state, 'sampleRate:', audioCtx.sampleRate);
  }
  if (audioCtx.state === 'suspended') {
    console.log('[AudioCtx] Resuming from suspended state');
    audioCtx.resume();
  }
  return audioCtx;
}

export function getAudioCtx() {
  return audioCtx;
}

export class AudioPlayer {
  constructor(containerEl) {
    this.container = containerEl;
    this.sampleRate = 24000;
    this.fullSamples = new Float32Array(0);
    this.totalDuration = 0;
    this.paragraphBoundaries = [];
    this.isPlaying = false;
    this.paused = false;
    this.currentSource = null;
    this.startTime = 0;
    this.startOffset = 0;
    this.playbackRate = 1;
    this.volume = 0.8;
    this.gainNode = null;
    this.animFrameId = null;

    if (this.container) this._buildUI();
  }

  _buildUI() {
    this.container.innerHTML = `
      <div class="audio-player">
        <div class="player-controls">
          <button class="player-btn" data-action="prev-para" title="Previous paragraph">⏮</button>
          <button class="player-btn" data-action="skip-back" title="Back 5s">⏪</button>
          <button class="player-btn play-pause" data-action="toggle" title="Play/Pause">⏸</button>
          <button class="player-btn" data-action="skip-fwd" title="Forward 5s">⏩</button>
          <button class="player-btn" data-action="next-para" title="Next paragraph">⏭</button>
          <span class="time-display">0:00 / 0:00</span>
        </div>
        <div class="seek-bar">
          <input type="range" min="0" max="1000" value="0" class="seek-slider">
        </div>
        <div class="player-options">
          <select class="speed-select">
            <option value="0.5">0.5x</option>
            <option value="0.75">0.75x</option>
            <option value="1" selected>1x</option>
            <option value="1.25">1.25x</option>
            <option value="1.5">1.5x</option>
            <option value="2">2x</option>
          </select>
          <input type="range" min="0" max="100" value="80" class="volume-slider" title="Volume">
        </div>
      </div>
    `;

    const el = this.container.querySelector('.audio-player');

    el.querySelectorAll('.player-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        ensureAudioCtx();  // Resume via user gesture (button click)
        const action = btn.dataset.action;
        if (action === 'toggle') this.toggle();
        else if (action === 'skip-back') this.skipBack(5);
        else if (action === 'skip-fwd') this.skipForward(5);
        else if (action === 'prev-para') this.prevParagraph();
        else if (action === 'next-para') this.nextParagraph();
      });
    });

    const seekSlider = el.querySelector('.seek-slider');
    seekSlider.addEventListener('input', () => {
      if (this.totalDuration === 0) return;
      const fraction = seekSlider.value / 1000;
      this.seek(fraction * this.totalDuration);
    });

    el.querySelector('.speed-select').addEventListener('change', (e) => {
      this.setSpeed(parseFloat(e.target.value));
    });

    el.querySelector('.volume-slider').addEventListener('input', (e) => {
      this.setVolume(e.target.value / 100);
    });
  }

  appendChunk(base64wav) {
    const ctx = ensureAudioCtx();
    const binary = atob(base64wav);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);

    ctx.decodeAudioData(bytes.buffer.slice(0), (buffer) => {
      this.sampleRate = buffer.sampleRate;
      const chunkData = buffer.getChannelData(0);

      const newSamples = new Float32Array(this.fullSamples.length + chunkData.length);
      newSamples.set(this.fullSamples);
      newSamples.set(chunkData, this.fullSamples.length);
      this.fullSamples = newSamples;

      this.totalDuration = this.fullSamples.length / this.sampleRate;
      this.paragraphBoundaries.push(this.totalDuration);
      this._updateTimeDisplay();

      if (!this.paused) {
        const currentPos = this.isPlaying ? this._getCurrentTime() : 0;
        this._playFromOffset(currentPos);
      }
    });
  }

  finalize() {
    this._updateTimeDisplay();
  }

  _playFromOffset(offset) {
    const ctx = ensureAudioCtx();
    if (this.fullSamples.length === 0) return;

    // If context is still suspended (no user gesture yet), wait for it to resume
    if (ctx.state === 'suspended') {
      console.log('[AudioPlayer] Context suspended, waiting for resume before playing');
      ctx.resume().then(() => this._playFromOffset(offset));
      return;
    }

    this._stopSource();

    if (!this.gainNode) {
      this.gainNode = ctx.createGain();
      this.gainNode.gain.value = this.volume;
      this.gainNode.connect(ctx.destination);
      console.log('[AudioPlayer] GainNode created, volume:', this.volume, 'destination channels:', ctx.destination.channelCount);
    }

    const buffer = ctx.createBuffer(1, this.fullSamples.length, this.sampleRate);
    buffer.getChannelData(0).set(this.fullSamples);

    this.currentSource = ctx.createBufferSource();
    this.currentSource.buffer = buffer;
    this.currentSource.playbackRate.value = this.playbackRate;
    this.currentSource.connect(this.gainNode);

    console.log('[AudioPlayer] Playing from', offset.toFixed(2) + 's',
      '| buffer:', buffer.duration.toFixed(2) + 's',
      '| rate:', this.playbackRate + 'x',
      '| ctx.state:', ctx.state,
      '| sampleRate:', this.sampleRate);

    this.currentSource.onended = () => {
      if (this.currentSource && this.isPlaying) {
        this.isPlaying = false;
        this.startOffset = 0;
        this._updatePlayPauseBtn();
        this._stopAnimation();
        this._updateTimeDisplay();
      }
    };

    this.currentSource.start(0, offset);
    this.startTime = ctx.currentTime;
    this.startOffset = offset;
    this.isPlaying = true;
    this.paused = false;
    this._updatePlayPauseBtn();
    this._startAnimation();
  }

  _stopSource() {
    if (this.currentSource) {
      try {
        this.currentSource.onended = null;
        this.currentSource.stop();
      } catch (e) { /* already stopped */ }
      this.currentSource = null;
    }
  }

  play() {
    if (this.isPlaying || this.fullSamples.length === 0) return;
    this._playFromOffset(this.startOffset);
  }

  pause() {
    if (!this.isPlaying) return;
    this.paused = true;
    this.startOffset = this._getCurrentTime();
    this._stopSource();
    this.isPlaying = false;
    this._updatePlayPauseBtn();
    this._stopAnimation();
  }

  toggle() {
    if (this.isPlaying) this.pause();
    else this.play();
  }

  seek(seconds) {
    seconds = Math.max(0, Math.min(seconds, this.totalDuration));
    const wasPlaying = this.isPlaying;
    if (wasPlaying) {
      this._stopSource();
      this.isPlaying = false;
    }
    this.startOffset = seconds;
    this._updateTimeDisplay();
    if (wasPlaying) this._playFromOffset(seconds);
  }

  skipForward(s) { this.seek(this._getCurrentTime() + s); }
  skipBack(s) { this.seek(this._getCurrentTime() - s); }

  nextParagraph() {
    const current = this._getCurrentTime();
    const next = this.paragraphBoundaries.find(t => t > current + 0.1);
    if (next !== undefined) this.seek(next);
  }

  prevParagraph() {
    const current = this._getCurrentTime();
    let prev = 0;
    for (const t of this.paragraphBoundaries) {
      if (t >= current - 0.5) break;
      prev = t;
    }
    this.seek(prev);
  }

  setSpeed(rate) {
    this.playbackRate = rate;
    if (this.isPlaying) {
      this.seek(this._getCurrentTime());
    }
  }

  setVolume(level) {
    this.volume = level;
    if (this.gainNode) this.gainNode.gain.value = level;
  }

  _getCurrentTime() {
    if (!this.isPlaying) return this.startOffset;
    const ctx = getAudioCtx();
    const elapsed = (ctx.currentTime - this.startTime) * this.playbackRate;
    return Math.min(this.startOffset + elapsed, this.totalDuration);
  }

  _formatTime(s) {
    const m = Math.floor(s / 60);
    const sec = Math.floor(s % 60);
    return `${m}:${sec.toString().padStart(2, '0')}`;
  }

  _updateTimeDisplay() {
    if (!this.container) return;
    const current = this._getCurrentTime();
    const timeEl = this.container.querySelector('.time-display');
    if (timeEl) timeEl.textContent = `${this._formatTime(current)} / ${this._formatTime(this.totalDuration)}`;
    const seekSlider = this.container.querySelector('.seek-slider');
    if (seekSlider && this.totalDuration > 0) {
      seekSlider.value = Math.round((current / this.totalDuration) * 1000);
    }
  }

  _updatePlayPauseBtn() {
    if (!this.container) return;
    const btn = this.container.querySelector('.play-pause');
    if (btn) btn.textContent = this.isPlaying ? '⏸' : '▶';
  }

  _startAnimation() {
    const update = () => {
      this._updateTimeDisplay();
      if (this.isPlaying) this.animFrameId = requestAnimationFrame(update);
    };
    this.animFrameId = requestAnimationFrame(update);
  }

  _stopAnimation() {
    if (this.animFrameId) {
      cancelAnimationFrame(this.animFrameId);
      this.animFrameId = null;
    }
  }
}
