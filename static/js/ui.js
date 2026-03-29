import { renderMarkdown } from './markdown.js';

export function setStatus(text, active) {
  const el = document.getElementById('statusIndicator');
  el.textContent = active ? '\u25CF ' + text : text;
  el.className = 'status-indicator' + (active ? ' active' : '');
}

export function addMessage(type, text) {
  const el = document.createElement('div');
  el.className = `message ${type}`;
  if (type === 'assistant') {
    el.innerHTML = renderMarkdown(text);
  } else {
    el.textContent = text;
  }
  document.getElementById('chatArea').appendChild(el);
  scrollToBottom();
}

export function scrollToBottom() {
  const area = document.getElementById('chatArea');
  area.scrollTop = area.scrollHeight;
}
