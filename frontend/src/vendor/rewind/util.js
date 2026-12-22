// Shared helpers.

// Build DOM nodes without innerHTML, so track/artist names can never inject markup.
export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'style') for (const [p, val] of Object.entries(v)) el.style.setProperty(p, val);
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

// Normalised key for matching names across services ("Beyoncé" == "beyonce").
export function norm(s) {
  return (s || '').toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '')
    .replace(/\s*[([].*?(remaster|deluxe|edition|version|mono|stereo).*?[)\]]/g, '')
    .replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
}

// Downtify: `text` with the first `part` of it in bold.
export function strong(text, part) {
  const at = part ? text.indexOf(part) : -1;
  if (at < 0) return [text];
  return [text.slice(0, at), h('b', {}, part), text.slice(at + part.length)];
}

export const fmt = n => Math.round(n).toLocaleString('en-US');

// "1 play", "2 plays"
export const plural = (n, word) => `${fmt(n)} ${word}${Math.round(n) === 1 ? '' : 's'}`;

export const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
  'August', 'September', 'October', 'November', 'December'];
export const DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

export function hourLabel(h) {
  const suffix = h < 12 ? 'am' : 'pm';
  return `${h % 12 || 12}${suffix}`;
}

// Run async jobs with a fixed concurrency.
export async function pool(items, limit, fn) {
  const out = new Array(items.length);
  let i = 0;
  const workers = Array.from({ length: Math.min(limit, items.length) }, async () => {
    while (i < items.length) { const idx = i++; out[idx] = await fn(items[idx], idx); }
  });
  await Promise.all(workers);
  return out;
}

// Deterministic hash for generated colours/art.
export function hashStr(s) {
  let x = 2166136261;
  for (let i = 0; i < s.length; i++) { x ^= s.charCodeAt(i); x = Math.imul(x, 16777619); }
  return x >>> 0;
}
