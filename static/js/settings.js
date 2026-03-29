import { ensureAudioCtx } from './audio-player.js';
import { setStatus } from './ui.js';

let providersData = {};
let effectsSchema = {};
let currentChainDescriptors = [];

export function toggleSettings() {
  document.getElementById('settingsOverlay').classList.toggle('open');
  document.getElementById('settingsPanel').classList.toggle('open');
}

export async function updateSetting(key, value) {
  try {
    const body = {};
    body[key] = value;
    await fetch('/api/config', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch (e) {
    console.error('Failed to update setting:', e);
  }
}

export function clearHistory(ws) {
  if (ws && ws.readyState === 1) {
    ws.send(JSON.stringify({ action: 'clear' }));
  }
}

export function loadSession(sessionId, ws) {
  if (!sessionId || !ws || ws.readyState !== 1) return;
  ws.send(JSON.stringify({ action: 'load', session_id: sessionId }));
}

export async function loadProviders() {
  try {
    const res = await fetch('/api/providers');
    providersData = await res.json();

    const providerSel = document.getElementById('providerSelect');
    providerSel.innerHTML = '';
    Object.keys(providersData).forEach(p => {
      providerSel.add(new Option(p, p));
    });

    ['enhProviderSelect', 'probProviderSelect', 'synthProviderSelect'].forEach(id => {
      const sel = document.getElementById(id);
      sel.innerHTML = '<option value="">(default)</option>';
      Object.keys(providersData).forEach(p => {
        sel.add(new Option(p, p));
      });
    });
  } catch (e) {
    console.error('Failed to load providers:', e);
  }
}

export function refreshModelsForProvider(providerName, modelSelectId) {
  const sel = document.getElementById(modelSelectId);
  const currentVal = sel.value;
  sel.innerHTML = '';
  if (modelSelectId !== 'modelSelect') {
    sel.add(new Option('(default)', ''));
  }
  const models = providersData[providerName] || [];
  models.forEach(m => sel.add(new Option(m, m)));
  if ([...sel.options].some(o => o.value === currentVal)) {
    sel.value = currentVal;
  }
}

export async function loadSettings() {
  try {
    const [configRes, modelsRes, voicesRes, chainsRes, historyRes] = await Promise.all([
      fetch('/api/config').then(r => r.json()),
      fetch('/api/models').then(r => r.json()),
      fetch('/api/voices').then(r => r.json()),
      fetch('/api/chains').then(r => r.json()),
      fetch('/api/history').then(r => r.json()),
    ]);

    await loadProviders();
    document.getElementById('providerSelect').value = configRes.provider || 'ollama';
    document.getElementById('enhProviderSelect').value = configRes.enhancement_provider || '';
    document.getElementById('probProviderSelect').value = configRes.probing_provider || '';
    document.getElementById('synthProviderSelect').value = configRes.synthesis_provider || '';

    const modelSel = document.getElementById('modelSelect');
    modelsRes.models.forEach(m => {
      modelSel.add(new Option(m, m, false, m === configRes.ollama_model));
    });

    ['enhModelSelect', 'probModelSelect', 'synthModelSelect'].forEach(id => {
      const sel = document.getElementById(id);
      sel.add(new Option('(default)', '', true));
      modelsRes.models.forEach(m => sel.add(new Option(m, m)));
    });
    document.getElementById('enhModelSelect').value = configRes.enhancement_model || '';
    document.getElementById('probModelSelect').value = configRes.probing_model || '';
    document.getElementById('synthModelSelect').value = configRes.synthesis_model || '';

    const voiceSel = document.getElementById('voiceSelect');
    voicesRes.voices.forEach(v => {
      const label = v.replace('af_', 'Am.F: ').replace('am_', 'Am.M: ')
                      .replace('bf_', 'Br.F: ').replace('bm_', 'Br.M: ');
      voiceSel.add(new Option(label, v, false, v === configRes.voice));
    });

    const chainSel = document.getElementById('chainSelect');
    Object.entries(chainsRes.chains).forEach(([k, v]) => {
      chainSel.add(new Option(`${k} — ${v}`, k, false, k === configRes.default_chain));
    });

    document.getElementById('smartToggle').checked = configRes.use_smart_selection;
    document.getElementById('effectsToggle').checked = configRes.enable_effects;
    document.getElementById('saveAudioToggle').checked = configRes.save_audio;

    const sessSel = document.getElementById('sessionSelect');
    historyRes.sessions.forEach(s => {
      sessSel.add(new Option(`${s.timestamp} (${s.message_count} msgs)`, s.timestamp));
    });

    loadEffectsSchema();

  } catch (e) {
    console.error('Failed to load settings:', e);
  }
}

// Effects Editor
async function loadEffectsSchema() {
  try {
    const res = await fetch('/api/effects/schema');
    effectsSchema = await res.json();

    const addSel = document.getElementById('addEffectSelect');
    addSel.innerHTML = '<option value="">-- Choose Effect --</option>';
    Object.keys(effectsSchema).forEach(name => {
      addSel.add(new Option(name, name));
    });

    const presetSel = document.getElementById('effectsPresetSelect');
    const chainsRes = await fetch('/api/chains').then(r => r.json());
    Object.keys(chainsRes.chains).forEach(name => {
      presetSel.add(new Option(name, name));
    });
  } catch (e) {
    console.error('Failed to load effects schema:', e);
  }
}

export async function loadPresetChain(name) {
  if (!name) return;
  try {
    const res = await fetch(`/api/effects/chain/${name}`);
    const data = await res.json();
    currentChainDescriptors = data.chain;
    renderEffectsChain();
  } catch (e) {
    console.error('Failed to load preset chain:', e);
  }
}

function renderEffectsChain() {
  const container = document.getElementById('effectsChainList');
  container.innerHTML = '';

  currentChainDescriptors.forEach((desc, index) => {
    if (desc.type === 'Mix') return;

    const card = document.createElement('div');
    card.className = 'effect-card';

    const header = document.createElement('div');
    header.className = 'effect-card-header';
    header.innerHTML = `<span>${desc.type}</span>`;

    const removeBtn = document.createElement('button');
    removeBtn.className = 'remove-effect-btn';
    removeBtn.textContent = '\u00d7';
    removeBtn.onclick = (e) => {
      e.stopPropagation();
      currentChainDescriptors.splice(index, 1);
      renderEffectsChain();
    };
    header.appendChild(removeBtn);

    const body = document.createElement('div');
    body.className = 'effect-card-body';

    header.onclick = () => body.classList.toggle('open');

    const schema = effectsSchema[desc.type];
    if (schema && schema.params) {
      Object.entries(desc.params).forEach(([paramName, value]) => {
        const paramInfo = schema.params[paramName];
        if (!paramInfo) return;

        const paramDiv = document.createElement('div');
        paramDiv.className = 'effect-param';

        const label = document.createElement('label');
        label.innerHTML = `<span>${paramName}</span><span class="param-value">${value}</span>`;

        const slider = document.createElement('input');
        slider.type = 'range';
        slider.min = paramInfo.min;
        slider.max = paramInfo.max;
        slider.step = paramInfo.step;
        slider.value = value;
        slider.oninput = () => {
          const v = parseFloat(slider.value);
          desc.params[paramName] = v;
          label.querySelector('.param-value').textContent = v;
        };

        paramDiv.appendChild(label);
        paramDiv.appendChild(slider);
        body.appendChild(paramDiv);
      });
    }

    card.appendChild(header);
    card.appendChild(body);
    container.appendChild(card);
  });
}

export function addEffectFromSelect() {
  const sel = document.getElementById('addEffectSelect');
  const effectType = sel.value;
  if (!effectType || !effectsSchema[effectType]) return;

  const params = {};
  Object.entries(effectsSchema[effectType].params).forEach(([name, info]) => {
    params[name] = info.default;
  });

  currentChainDescriptors.push({ type: effectType, params });
  renderEffectsChain();
  sel.value = '';
}

export async function previewEffects() {
  try {
    setStatus('Generating preview...', true);
    const res = await fetch('/api/effects/preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ chain: currentChainDescriptors }),
    });
    const data = await res.json();
    if (data.audio) {
      const audioCtx = ensureAudioCtx();
      const binary = atob(data.audio);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
      audioCtx.decodeAudioData(bytes.buffer.slice(0), (buffer) => {
        const source = audioCtx.createBufferSource();
        source.buffer = buffer;
        source.connect(audioCtx.destination);
        source.start(0);
      });
    }
    setStatus('Ready', false);
  } catch (e) {
    console.error('Preview failed:', e);
    setStatus('Preview failed', false);
  }
}

export async function saveCustomChain() {
  try {
    await fetch('/api/effects/custom', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ chain: currentChainDescriptors }),
    });
    setStatus('Custom chain saved', false);
  } catch (e) {
    console.error('Failed to save custom chain:', e);
  }
}

export function resetEffects() {
  currentChainDescriptors = [];
  document.getElementById('effectsChainList').innerHTML = '';
  document.getElementById('effectsPresetSelect').value = '';
}
