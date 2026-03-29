import { AudioPlayer } from './audio-player.js';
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
let currentAssistantAudioChunks = [];
let currentAudioPlayer = null;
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

  addMessage('user', query);
  input.value = '';
  setProcessing(true);
  currentAssistantEl = null;
  currentAssistantAudioChunks = [];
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

    const playerContainer = document.createElement('div');
    playerContainer.className = 'player-container';
    currentAssistantEl.appendChild(playerContainer);
    currentAudioPlayer = new AudioPlayer(playerContainer);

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

function finalizeAssistantMessage() {
  if (currentAudioPlayer) {
    currentAudioPlayer.finalize();
  }
  currentAssistantEl = null;
  currentAssistantAudioChunks = [];
  currentAudioPlayer = null;
}

function setProcessing(val) {
  processing = val;
  document.getElementById('queryInput').disabled = val;
  document.getElementById('sendBtn').disabled = val;
  if (!val) document.getElementById('queryInput').focus();
}

// --- Audio ---
function queueAudio(base64wav) {
  if (currentAudioPlayer) {
    currentAudioPlayer.appendChunk(base64wav);
  }
}

// --- Speed Reader ---
function toggleSpeedReader() {
  speedReaderActive = !speedReaderActive;
  const panel = document.getElementById('speedReaderPanel');
  const btn = document.getElementById('srToggleBtn');
  panel.classList.toggle('open', speedReaderActive);
  btn.classList.toggle('active', speedReaderActive);

  if (speedReaderActive) {
    if (currentAudioPlayer) speedReader.setAudioPlayer(currentAudioPlayer);
    speedReader.start();
  } else {
    speedReader.stop();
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
      if (currentAudioPlayer) currentAudioPlayer.toggle();
      return;
    }

    // Arrow Left/Right: skip audio 5s
    if (e.key === 'ArrowLeft') {
      e.preventDefault();
      if (currentAudioPlayer) currentAudioPlayer.skipBack(5);
      return;
    }
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      if (currentAudioPlayer) currentAudioPlayer.skipForward(5);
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
