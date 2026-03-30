export class SpeedReader {
  constructor(wordEl, contextEl, statusEl) {
    this.wordEl = wordEl;
    this.contextEl = contextEl;
    this.statusEl = statusEl;
    this.paragraphTexts = [];
    this.audioPlayer = null;
    this.timeline = [];
    this.timelineBoundaryCount = 0;
    this.animFrameId = null;
    this.lastWordIndex = -1;
    this.active = false;
  }

  setAudioPlayer(player) {
    this.audioPlayer = player;
    this.timeline = [];
    this.timelineBoundaryCount = 0;
    this.lastWordIndex = -1;
  }

  addParagraph(text) {
    const words = text.trim().split(/\s+/).filter(w => w.length > 0);
    if (words.length === 0) return;
    const fullText = words.join(' ');
    const sentenceStrs = fullText.match(/[^.!?]+[.!?]+|[^.!?]+$/g) || [fullText];
    const sentences = [];
    let wc = 0;
    for (const s of sentenceStrs) {
      const sWords = s.trim().split(/\s+/).filter(w => w.length > 0);
      sentences.push({ start: wc, end: wc + sWords.length });
      wc += sWords.length;
    }
    this.paragraphTexts.push({ words, sentences });
  }

  _ensureTimeline() {
    if (!this.audioPlayer) return;
    const boundaries = this.audioPlayer.paragraphBoundaries;
    if (boundaries.length === this.timelineBoundaryCount) return;
    this.timelineBoundaryCount = boundaries.length;

    this.timeline = [];
    const count = Math.min(this.paragraphTexts.length, boundaries.length);
    for (let pi = 0; pi < count; pi++) {
      const p = this.paragraphTexts[pi];
      const audioStart = pi === 0 ? 0 : boundaries[pi - 1];
      const audioEnd = boundaries[pi];
      const paraDuration = audioEnd - audioStart;
      if (paraDuration <= 0) continue;

      const weights = p.words.map((w, wi) => {
        let weight = this._estimateSyllables(w);
        // Punctuation pauses
        if (/[.!?]$/.test(w)) weight += 0.5;       // sentence end: long pause
        else if (/[;:]$/.test(w)) weight += 0.3;    // semicolon/colon: medium pause
        else if (/[,]$/.test(w)) weight += 0.2;     // comma: short pause
        // Sentence-start words get extra time (reader needs to context-switch)
        const isSentenceStart = wi === 0 || /[.!?]$/.test(p.words[wi - 1] || '');
        if (isSentenceStart) weight += 0.3;
        return weight;
      });
      const totalWeight = weights.reduce((a, b) => a + b, 0);

      let currentTime = audioStart;
      for (let wi = 0; wi < p.words.length; wi++) {
        const wordDuration = (weights[wi] / totalWeight) * paraDuration;
        let sentence = p.sentences[0];
        for (const s of p.sentences) {
          if (wi >= s.start && wi < s.end) { sentence = s; break; }
        }
        this.timeline.push({
          word: p.words[wi],
          startTime: currentTime,
          endTime: currentTime + wordDuration,
          orpIndex: this._getORPIndex(p.words[wi]),
          paraIndex: pi,
          wordIndexInPara: wi,
          sentenceStart: sentence.start,
          sentenceEnd: sentence.end
        });
        currentTime += wordDuration;
      }
    }
  }

  _getORPIndex(word) {
    // Spritz-standard ORP: strip trailing punctuation, use lookup table
    const clean = word.replace(/[^a-zA-Z0-9]/g, '');
    const len = clean.length || word.length;
    if (len <= 1) return 0;
    if (len <= 5) return 1;
    if (len <= 9) return 2;
    if (len <= 13) return 3;
    return 4;
  }

  start() {
    this.active = true;
    this._animate();
  }

  stop() {
    this.active = false;
    if (this.animFrameId) {
      cancelAnimationFrame(this.animFrameId);
      this.animFrameId = null;
    }
  }

  reset() {
    this.stop();
    this.timeline = [];
    this.timelineBoundaryCount = 0;
    this.paragraphTexts = [];
    this.lastWordIndex = -1;
    this.wordEl.innerHTML = '';
    this.contextEl.innerHTML = '';
    this.statusEl.textContent = '';
  }

  _animate() {
    if (!this.active) return;
    this._renderCurrentWord();
    this.animFrameId = requestAnimationFrame(() => this._animate());
  }

  _renderCurrentWord() {
    if (!this.audioPlayer) {
      this.statusEl.textContent = 'Waiting for audio...';
      return;
    }

    this._ensureTimeline();

    if (this.timeline.length === 0) {
      this.statusEl.textContent = 'Waiting for audio...';
      return;
    }

    const currentTime = this.audioPlayer._getCurrentTime();

    let idx = -1;
    for (let i = 0; i < this.timeline.length; i++) {
      if (currentTime >= this.timeline[i].startTime && currentTime < this.timeline[i].endTime) {
        idx = i;
        break;
      }
    }
    if (idx === -1 && this.timeline.length > 0 && currentTime >= this.timeline[this.timeline.length - 1].endTime) {
      idx = this.timeline.length - 1;
    }

    if (idx === -1 || idx === this.lastWordIndex) return;
    this.lastWordIndex = idx;

    const entry = this.timeline[idx];
    const word = entry.word;
    const orpIdx = entry.orpIndex;

    const before = word.substring(0, orpIdx);
    const orp = word[orpIdx] || '';
    const after = word.substring(orpIdx + 1);
    // Fixed-position ORP: before is right-aligned, ORP is at center, after is left-aligned
    this.wordEl.innerHTML =
      `<span class="orp-before">${this._esc(before)}</span><span class="orp">${this._esc(orp)}</span><span class="orp-after">${this._esc(after)}</span>`;

    const para = this.paragraphTexts[entry.paraIndex];
    if (para) {
      const sentenceWords = para.words.slice(entry.sentenceStart, entry.sentenceEnd);
      const wordInSentence = entry.wordIndexInPara - entry.sentenceStart;
      this.contextEl.innerHTML = sentenceWords.map((w, i) =>
        i === wordInSentence
          ? `<span class="current-word">${this._esc(w)}</span>`
          : this._esc(w)
      ).join(' ');
    }

    // Calculate effective WPM based on current playback rate
    const rate = this.audioPlayer.playbackRate || 1;
    const totalWords = this.timeline.length;
    const totalAudioDur = this.audioPlayer.totalDuration;
    const effectiveWPM = totalAudioDur > 0 ? Math.round((totalWords / totalAudioDur) * 60 * rate) : 0;
    this.statusEl.textContent = `${idx + 1} / ${totalWords} words — ${effectiveWPM} WPM`;
  }

  _estimateSyllables(word) {
    const clean = word.replace(/[^a-zA-Z]/g, '');
    if (clean.length <= 2) return 1;
    const vowelGroups = clean.match(/[aeiouy]+/gi);
    let count = vowelGroups ? vowelGroups.length : 1;
    // Subtract silent e at end
    if (/e$/i.test(clean) && count > 1) count--;
    return Math.max(1, count);
  }

  _esc(text) {
    return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }
}
