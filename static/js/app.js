import { AudioPlayer, ensureAudioCtx } from './audio-player.js';
import { SpeedReader } from './speed-reader.js';
import { renderMarkdown } from './markdown.js';
import { setStatus, addMessage, scrollToBottom } from './ui.js';
import {
  toggleSettings,
  updateSetting,
  clearHistory,
  loadSession,
  loadProviders,
  refreshModelsForProvider,
  loadSettings,
  loadPresetChain,
  addEffectFromSelect,
  previewEffects,
  saveCustomChain,
  resetEffects,
} from './settings.js';

// --- State ---
let ws = null;
let processing = false;
let chatMode = 'deep';
let currentAssistantEl = null;
let currentAudioPlayer = null;
let lastAudioPlayer = null;  // persists after finalize for floating player
let speedReaderActive = false;
let speedReader = null;

// --- Expose to inline handlers ---
window.toggleMode = toggleMode;
window.sendMessage = sendMessage;
window.toggleSettings = toggleSettings;
window.toggleSpeedReader = toggleSpeedReader;
window.updateSetting = updateSetting;
window.clearHistory = () => clearHistory(ws);
window.loadSession = (id) => loadSession(id, ws);
window.loadProviders = loadProviders;
window.refreshModelsForProvider = refreshModelsForProvider;
window.loadPresetChain = loadPresetChain;
window.addEffectFromSelect = addEffectFromSelect;
window.previewEffects = previewEffects;
window.saveCustomChain = saveCustomChain;
window.resetEffects = resetEffects;
window.shutdownServer = shutdownServer;

// --- Mode toggle ---
function toggleMode() {
  chatMode = chatMode === 'deep' ? 'quick' : 'deep';
  const btn = document.getElementById('modeBtn');
  btn.textContent = chatMode === 'deep' ? 'Deep' : 'Quick';
  btn.className = 'mode-btn ' + chatMode;
}

// --- WebSocket ---
function connectWS() {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
  ws = new WebSocket(`${proto}//${location.host}/ws/chat`);
  ws.onopen = () => setStatus('Connected', false);
  ws.onclose = () => {
    setStatus('Disconnected — reconnecting...', false);
    if (processing) {
      finalizeAssistantMessage();
      addMessage('error', 'Connection lost. Partial results preserved above. Reconnecting...');
      setProcessing(false);
    }
    setTimeout(connectWS, 2000);
  };
  ws.onerror = () => ws.close();
  ws.onmessage = (evt) => handleMessage(JSON.parse(evt.data));
}

// --- Message handling ---
function handleMessage(msg) {
  switch (msg.type) {
    case 'status':
      setStatus(`Step ${msg.step}: ${msg.message}`, true);
      break;
    case 'step_output':
      appendStepOutput(msg.step, msg.label, msg.text);
      break;
    case 'paragraph':
      appendAssistantParagraph(msg.text);
      break;
    case 'audio':
      queueAudio(msg.data);
      break;
    case 'done':
      setStatus('Ready', false);
      finalizeAssistantMessage();
      setProcessing(false);
      break;
    case 'tts_error':
      console.warn('TTS error (skipped):', msg.text);
      break;
    case 'error':
      addMessage('error', msg.message);
      setStatus('Error', false);
      setProcessing(false);
      break;
    case 'cleared':
      document.getElementById('chatArea').innerHTML = '';
      addMessage('status', 'Conversation cleared.');
      break;
    case 'loaded':
      document.getElementById('chatArea').innerHTML = '';
      msg.messages.forEach(m => addMessage(m.role === 'user' ? 'user' : 'assistant', m.content));
      addMessage('status', `Loaded session ${msg.session_id} (${msg.messages.length} messages)`);
      break;
  }
}

function sendMessage() {
  const input = document.getElementById('queryInput');
  const query = input.value.trim();
  if (!query || processing || !ws || ws.readyState !== 1) return;

  ensureAudioCtx();  // Resume AudioContext via user gesture (Send button click / Enter key)
  addMessage('user', query);
  input.value = '';
  setProcessing(true);
  currentAssistantEl = null;

  lastAudioPlayer = null;
  showFloatingPlayer(null);  // Hide floating player for new message
  ws.send(JSON.stringify({ query, mode: chatMode }));
}

function appendAssistantParagraph(text) {
  if (!currentAssistantEl) {
    currentAssistantEl = document.createElement('div');
    currentAssistantEl.className = 'message assistant';

    const contentDiv = document.createElement('div');
    contentDiv.className = 'message-content';
    contentDiv.innerHTML = renderMarkdown(text);
    currentAssistantEl.appendChild(contentDiv);

    document.getElementById('chatArea').appendChild(currentAssistantEl);

    // Create AudioPlayer without inline UI — floating player is the sole control surface
    currentAudioPlayer = new AudioPlayer(null);

    // Show floating player immediately as audio starts streaming
    lastAudioPlayer = currentAudioPlayer;
    showFloatingPlayer(currentAudioPlayer);

    speedReader.reset();
    speedReader.setAudioPlayer(currentAudioPlayer);
    if (speedReaderActive) speedReader.start();
  } else {
    const contentDiv = currentAssistantEl.querySelector('.message-content');
    if (contentDiv) {
      contentDiv.innerHTML += renderMarkdown(text);
    }
  }

  speedReader.addParagraph(text);
  scrollToBottom();
}

function appendStepOutput(step, label, text) {
  const container = document.createElement('div');
  container.className = 'step-output';
  const header = document.createElement('div');
  header.className = 'step-output-header';
  header.textContent = `Step ${step}: ${label}`;
  header.addEventListener('click', () => {
    body.classList.toggle('open');
    header.classList.toggle('open');
  });
  const body = document.createElement('div');
  body.className = 'step-output-body';
  body.innerHTML = renderMarkdown(text);
  container.appendChild(header);
  container.appendChild(body);
  document.getElementById('chatArea').appendChild(container);
  scrollToBottom();
}

function finalizeAssistantMessage() {
  if (currentAudioPlayer) {
    currentAudioPlayer.finalize();
    lastAudioPlayer = currentAudioPlayer;
    showFloatingPlayer(lastAudioPlayer);
  }
  currentAssistantEl = null;

  currentAudioPlayer = null;
}

function setProcessing(val) {
  processing = val;
  document.getElementById('queryInput').disabled = val;
  document.getElementById('sendBtn').disabled = val;
  if (!val) document.getElementById('queryInput').focus();
}

// --- Shutdown ---
function shutdownServer() {
  if (!confirm('Shut down the FlowLearn server?')) return;
  setStatus('Shutting down...', true);
  fetch('/api/shutdown', { method: 'POST' }).catch(() => {});
  setTimeout(() => {
    setStatus('Server stopped', false);
    document.getElementById('queryInput').disabled = true;
    document.getElementById('sendBtn').disabled = true;
  }, 500);
}

// --- Audio ---
function queueAudio(base64wav) {
  if (currentAudioPlayer) {
    currentAudioPlayer.appendChunk(base64wav);
  }
}

// --- Floating Player ---
let fpWired = false;
let fpAnimFrameId = null;

function showFloatingPlayer(player) {
  const fp = document.getElementById('floatingPlayer');
  if (!player) {
    fp.classList.remove('visible');
    stopFPUpdates();
    return;
  }
  fp.classList.add('visible');
  wireFPControls();
  startFPUpdates();
}

function wireFPControls() {
  if (fpWired) return;
  fpWired = true;

  const getPlayer = () => lastAudioPlayer || currentAudioPlayer;

  document.getElementById('fpTogglePlay').addEventListener('click', () => {
    ensureAudioCtx();
    const p = getPlayer(); if (p) p.toggle();
  });
  document.getElementById('fpSkipBack').addEventListener('click', () => {
    ensureAudioCtx();
    const p = getPlayer(); if (p) p.skipBack(5);
  });
  document.getElementById('fpSkipFwd').addEventListener('click', () => {
    ensureAudioCtx();
    const p = getPlayer(); if (p) p.skipForward(5);
  });
  document.getElementById('fpPrevPara').addEventListener('click', () => {
    ensureAudioCtx();
    const p = getPlayer(); if (p) p.prevParagraph();
  });
  document.getElementById('fpNextPara').addEventListener('click', () => {
    ensureAudioCtx();
    const p = getPlayer(); if (p) p.nextParagraph();
  });
  document.getElementById('fpSeekSlider').addEventListener('input', (e) => {
    const p = getPlayer();
    if (p && p.totalDuration > 0) p.seek((e.target.value / 1000) * p.totalDuration);
  });
  document.getElementById('fpSpeedSelect').addEventListener('change', (e) => {
    const p = getPlayer();
    if (p) p.setSpeed(parseFloat(e.target.value));
  });
  document.getElementById('fpVolumeSlider').addEventListener('input', (e) => {
    const p = getPlayer();
    if (p) p.setVolume(e.target.value / 100);
  });
}

function startFPUpdates() {
  stopFPUpdates();
  const update = () => {
    const p = lastAudioPlayer || currentAudioPlayer;
    if (!p) return;
    const current = p._getCurrentTime();
    const total = p.totalDuration;
    document.getElementById('fpTimeDisplay').textContent = `${p._formatTime(current)} / ${p._formatTime(total)}`;
    const seekEl = document.getElementById('fpSeekSlider');
    if (total > 0) seekEl.value = Math.round((current / total) * 1000);
    document.getElementById('fpTogglePlay').textContent = p.isPlaying ? '⏸' : '▶';
    fpAnimFrameId = requestAnimationFrame(update);
  };
  fpAnimFrameId = requestAnimationFrame(update);
}

function stopFPUpdates() {
  if (fpAnimFrameId) {
    cancelAnimationFrame(fpAnimFrameId);
    fpAnimFrameId = null;
  }
}

// --- Speed Reader ---
let srControlsWired = false;
let srAnimFrameId = null;

function toggleSpeedReader() {
  speedReaderActive = !speedReaderActive;
  const panel = document.getElementById('speedReaderPanel');
  const btn = document.getElementById('srToggleBtn');
  panel.classList.toggle('open', speedReaderActive);
  btn.classList.toggle('active', speedReaderActive);

  if (speedReaderActive) {
    const player = lastAudioPlayer || currentAudioPlayer;
    if (player) speedReader.setAudioPlayer(player);
    wireSpeedReaderControls();
    speedReader.start();
    startSRControlUpdates();
    document.getElementById('floatingPlayer').classList.remove('visible');
    stopFPUpdates();
  } else {
    speedReader.stop();
    stopSRControlUpdates();
    // Restore floating player if there's an active audio player
    if (lastAudioPlayer || currentAudioPlayer) {
      showFloatingPlayer(lastAudioPlayer || currentAudioPlayer);
    }
  }
}

function wireSpeedReaderControls() {
  if (srControlsWired) return;
  srControlsWired = true;

  const getPlayer = () => lastAudioPlayer || currentAudioPlayer;

  document.getElementById('srTogglePlay').addEventListener('click', () => {
    ensureAudioCtx();
    const p = getPlayer(); if (p) p.toggle();
  });
  document.getElementById('srSkipBack').addEventListener('click', () => {
    ensureAudioCtx();
    const p = getPlayer(); if (p) p.skipBack(5);
  });
  document.getElementById('srSkipFwd').addEventListener('click', () => {
    ensureAudioCtx();
    const p = getPlayer(); if (p) p.skipForward(5);
  });
  document.getElementById('srPrevPara').addEventListener('click', () => {
    ensureAudioCtx();
    const p = getPlayer(); if (p) p.prevParagraph();
  });
  document.getElementById('srNextPara').addEventListener('click', () => {
    ensureAudioCtx();
    const p = getPlayer(); if (p) p.nextParagraph();
  });
  document.getElementById('srSeekSlider').addEventListener('input', (e) => {
    const p = getPlayer();
    if (p && p.totalDuration > 0) {
      p.seek((e.target.value / 1000) * p.totalDuration);
    }
  });
  document.getElementById('srSpeedSelect').addEventListener('change', (e) => {
    const p = getPlayer();
    if (p) p.setSpeed(parseFloat(e.target.value));
  });
  document.getElementById('srVolumeSlider').addEventListener('input', (e) => {
    const p = getPlayer();
    if (p) p.setVolume(e.target.value / 100);
  });
}

function startSRControlUpdates() {
  const update = () => {
    if (!speedReaderActive) return;
    const p = lastAudioPlayer || currentAudioPlayer;
    if (p) {
      const current = p._getCurrentTime();
      const total = p.totalDuration;
      const timeEl = document.getElementById('srTimeDisplay');
      timeEl.textContent = `${p._formatTime(current)} / ${p._formatTime(total)}`;
      const seekEl = document.getElementById('srSeekSlider');
      if (total > 0) seekEl.value = Math.round((current / total) * 1000);
      const playBtn = document.getElementById('srTogglePlay');
      playBtn.textContent = p.isPlaying ? '⏸' : '▶';
    }
    srAnimFrameId = requestAnimationFrame(update);
  };
  srAnimFrameId = requestAnimationFrame(update);
}

function stopSRControlUpdates() {
  if (srAnimFrameId) {
    cancelAnimationFrame(srAnimFrameId);
    srAnimFrameId = null;
  }
}

// --- Keyboard shortcuts ---
function initKeyboardShortcuts() {
  document.addEventListener('keydown', (e) => {
    const input = document.getElementById('queryInput');
    const settingsOpen = document.getElementById('settingsPanel').classList.contains('open');
    const inputFocused = document.activeElement === input;

    // Ctrl+Enter: send message from anywhere
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault();
      sendMessage();
      return;
    }

    // Escape: close settings panel or speed reader
    if (e.key === 'Escape') {
      if (settingsOpen) {
        toggleSettings();
        e.preventDefault();
      } else if (speedReaderActive) {
        toggleSpeedReader();
        e.preventDefault();
      }
      return;
    }

    // Don't intercept keys when typing in input or settings
    if (inputFocused || settingsOpen) return;

    // Space: play/pause audio
    if (e.key === ' ' || e.code === 'Space') {
      e.preventDefault();
      if (currentAudioPlayer) {
        ensureAudioCtx();  // Resume via user gesture
        currentAudioPlayer.toggle();
      }
      return;
    }

    // Arrow Left/Right: skip audio 5s
    if (e.key === 'ArrowLeft') {
      e.preventDefault();
      if (currentAudioPlayer) {
        ensureAudioCtx();
        currentAudioPlayer.skipBack(5);
      }
      return;
    }
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      if (currentAudioPlayer) {
        ensureAudioCtx();
        currentAudioPlayer.skipForward(5);
      }
      return;
    }

    // R: toggle speed reader
    if (e.key === 'r' || e.key === 'R') {
      e.preventDefault();
      toggleSpeedReader();
      return;
    }
  });
}

// --- Init ---
function init() {
  speedReader = new SpeedReader(
    document.getElementById('speedReaderWord'),
    document.getElementById('speedReaderContext'),
    document.getElementById('speedReaderStatus')
  );
  loadSettings();
  connectWS();
  initKeyboardShortcuts();
  document.getElementById('queryInput').focus();
}

init();
