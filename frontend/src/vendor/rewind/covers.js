// Loads cover images as local blob: URLs (so they can be drawn into the PNG
// export, and Navidrome tokens never sit in the page), pulls a colour palette
// out of each, and paints generated art when a cover is missing.
import { hashStr, pool } from './util.js';

const cache = new Map();

async function loadBlobUrl(src) {
  if (!src) return null;
  if (src.startsWith('blob:') || src.startsWith('data:')) return src;
  if (!cache.has(src)) {
    cache.set(src, (async () => {
      try {
        const res = await fetch(src, { referrerPolicy: 'no-referrer' });
        if (!res.ok) return null;
        const blob = await res.blob();
        if (!blob.type.startsWith('image/') || blob.size < 200) return null;
        return URL.createObjectURL(blob);
      } catch { return null; }
    })());
  }
  return cache.get(src);
}

// Generated cover: layered blobs and rings, seeded by the name.
export function generatedCover(seed, size = 600) {
  const c = document.createElement('canvas');
  c.width = c.height = size;
  const g = c.getContext('2d');
  let x = hashStr(seed);
  const rnd = () => ((x = Math.imul(x ^ (x >>> 15), 2246822507) ^ Math.imul(x ^ (x >>> 13), 3266489909)) >>> 0) / 4294967296;
  const hue = rnd() * 360;
  g.fillStyle = `hsl(${hue} 55% 18%)`;
  g.fillRect(0, 0, size, size);
  for (let i = 0; i < 5; i++) {
    const r = size * (0.25 + rnd() * 0.5);
    const grad = g.createRadialGradient(rnd() * size, rnd() * size, 0, rnd() * size, rnd() * size, r);
    grad.addColorStop(0, `hsl(${(hue + rnd() * 120 - 60 + 360) % 360} 85% ${50 + rnd() * 20}% / 0.9)`);
    grad.addColorStop(1, 'transparent');
    g.fillStyle = grad;
    g.fillRect(0, 0, size, size);
  }
  g.strokeStyle = 'rgba(255,255,255,0.18)';
  g.lineWidth = size / 120;
  const cx = size * (0.3 + rnd() * 0.4), cy = size * (0.3 + rnd() * 0.4);
  for (let i = 1; i < 7; i++) { g.beginPath(); g.arc(cx, cy, i * size / 14, 0, Math.PI * 2); g.stroke(); }
  return c.toDataURL('image/jpeg', 0.9);
}

// Average colour of the most saturated pixels gives a vivid accent; overall mean gives a base.
export async function palette(url) {
  try {
    const img = await loadImage(url);
    const c = document.createElement('canvas');
    c.width = c.height = 32;
    const g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage(img, 0, 0, 32, 32);
    const d = g.getImageData(0, 0, 32, 32).data;
    const px = [];
    for (let i = 0; i < d.length; i += 4) {
      const [r, gg, b] = [d[i], d[i + 1], d[i + 2]];
      const max = Math.max(r, gg, b), min = Math.min(r, gg, b);
      px.push({ r, g: gg, b, sat: max ? (max - min) / max : 0, lum: (max + min) / 2 });
    }
    const vivid = px.filter(p => p.lum > 40 && p.lum < 230).sort((a, b) => b.sat - a.sat).slice(0, 80);
    const avg = arr => arr.length ? arr.reduce((s, p) => [s[0] + p.r, s[1] + p.g, s[2] + p.b], [0, 0, 0]).map(v => Math.round(v / arr.length)) : [120, 90, 200];
    return { accent: boost(avg(vivid)), base: avg(px) };
  } catch { return { accent: [180, 120, 255], base: [40, 30, 60] }; }
}

// Push a colour to a lively accent that stays readable on the dark background.
function boost([r, g, b]) {
  r /= 255; g /= 255; b /= 255;
  const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
  let hue = 0;
  if (d) hue = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  hue = (hue * 60 + 360) % 360;
  const l0 = (max + min) / 2, s0 = d ? d / (1 - Math.abs(2 * l0 - 1)) : 0;
  const sat = s0 < 0.12 ? s0 : Math.max(s0, 0.6), light = Math.min(0.74, Math.max(0.62, l0));
  const c = (1 - Math.abs(2 * light - 1)) * sat, x = c * (1 - Math.abs((hue / 60) % 2 - 1)), m = light - c / 2;
  const [r1, g1, b1] = hue < 60 ? [c, x, 0] : hue < 120 ? [x, c, 0] : hue < 180 ? [0, c, x] : hue < 240 ? [0, x, c] : hue < 300 ? [x, 0, c] : [c, 0, x];
  return [r1, g1, b1].map(v => Math.round((v + m) * 255));
}

export function loadImage(src) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = reject;
    img.src = src;
  });
}

// Fill in .cover (blob/data URL) and .colors for every item in the recap.
export async function prepareCovers(stats, onProgress) {
  const items = [
    ...stats.topArtists.map(a => ({ obj: a, src: a.imageSrc, seed: 'artist:' + a.name })),
    ...stats.topAlbums.map(a => ({ obj: a, src: a.coverSrc, seed: 'album:' + a.name + a.artist })),
    ...stats.topTracks.map(t => ({ obj: t, src: t.coverSrc, seed: 'album:' + (t.album || t.name) + t.artist })),
  ];
  let done = 0;
  await pool(items, 6, async it => {
    // Downtify: the first of several pictures that loads.
    for (const src of [it.src].flat()) it.obj.cover ||= await loadBlobUrl(src);
    it.obj.cover ||= generatedCover(it.seed);
    it.obj.colors = await palette(it.obj.cover);
    onProgress?.(++done, items.length);
  });
}
