// The story slides. Each builder returns { el, colors } and the player handles
// progress bars, tapping, keyboard and auto-advance.
// Downtify: every text comes from `s.words` (lib/yearStory.js), in the page's
// language; the player hands its keys to the page around it.
import { h, strong } from './util.js';

const rgb = c => `rgb(${c.join(' ')})`;
const FALLBACK = { accent: [196, 140, 255], base: [40, 24, 70] };

function frame(kind, colors, ...children) {
  const el = h('section', { class: `slide slide-${kind}` },
    h('div', { class: 'bg' }, h('i', { class: 'blob b1' }), h('i', { class: 'blob b2' }), h('i', { class: 'blob b3' })),
    h('div', { class: 'grain' }),
    h('div', { class: 'scan' }),
    h('div', { class: 'content' }, ...children));
  const c = colors || FALLBACK;
  el.style.setProperty('--accent', rgb(c.accent));
  el.style.setProperty('--base', rgb(c.base));
  return el;
}

// Stagger children in by setting an index each CSS animation reads.
const st = (i, el) => { el.style.setProperty('--i', i); el.classList.add('in'); return el; };

function counter(target, fmt) {
  const el = h('span', { class: 'count', 'data-target': Math.round(target) }, fmt(0));
  el._fmt = fmt;
  return el;
}

const img = (src, cls, alt = '') => h('img', { class: cls, src, alt, draggable: 'false' });

// Endless scrolling strip of text (two copies, the CSS slides one width over).
function marquee(text, cls = '', reverse = false) {
  const run = () => h('span', { 'aria-hidden': 'true' }, Array.from({ length: 6 }, () => [text, h('i', {}, '◀◀')]));
  return h('div', { class: `marquee ${cls}${reverse ? ' rev' : ''}`, 'aria-hidden': 'true' }, h('div', { class: 'track' }, run(), run()));
}

// Chromatic-split text: the red/cyan ghosts are pseudo-elements reading data-text.
const rgbText = (tag, cls, text) => h(tag, { class: `rgb ${cls}`, 'data-text': text }, text);

function intro(s) {
  const yy = String(s.year);
  const el = frame('intro', s.topArtists[0]?.colors,
    st(0, h('p', { class: 'eyebrow' }, s.words.title)),
    st(1, rgbText('h1', 'logo-rgb', 'REWIND')),
    st(2, h('div', { class: 'year-stack' }, rgbText('span', '', yy.slice(0, 2)), rgbText('span', '', yy.slice(2)))),
    st(3, h('p', { class: 'lede' }, s.words.lede)));
  el.prepend(marquee(`REWIND ${yy}`, 'band'));
  return el;
}

// If history starts well into the year (new server, or upgraded mid-year), say so.
function sinceNote(s) {
  if (!s.since || Date.parse(s.since) - Date.UTC(s.year, 0, 1) < 14 * 86400000) return null;
  return s.words.since(s.since);
}

function minutes(s) {
  return frame('minutes', s.topAlbums[0]?.colors,
    st(0, h('p', { class: 'eyebrow' }, s.words.listenedFor)),
    st(1, h('div', { class: 'huge' }, counter(s.totalMinutes, s.words.number))),
    st(2, h('p', { class: 'unit' }, s.words.minutes(s.totalMinutes))),
    st(3, h('p', { class: 'lede' }, s.words.nonStop(s.totalMinutes))),
    st(4, h('div', { class: 'chips' },
      h('span', { class: 'chip' }, strong(s.words.plays(s.totalPlays), s.words.number(s.totalPlays))),
      h('span', { class: 'chip' }, strong(s.words.artistCount(s.uniqueArtists), s.words.number(s.uniqueArtists))),
      h('span', { class: 'chip' }, strong(s.words.songCount(s.uniqueTracks), s.words.number(s.uniqueTracks))))),
    sinceNote(s) ? st(5, h('p', { class: 'fine' }, sinceNote(s))) : null);
}

function months(s) {
  const max = Math.max(...s.byMonth, 1);
  const bars = s.byMonth.map((v, i) => h('div', {
    class: `bar${i === s.peakMonth ? ' peak' : ''}`, role: 'listitem',
    'aria-label': `${s.words.month(i)}: ${s.words.plays(v)}`, title: `${s.words.month(i)}: ${s.words.plays(v)}`,
    style: { '--v': (v / max).toFixed(3), '--i': i },
  }, i === s.peakMonth ? h('span', { class: 'bar-val' }, s.words.number(v)) : null, h('span', { class: 'bar-lbl' }, s.words.monthInitial(i))));
  return frame('months', s.topTracks[0]?.colors,
    st(0, h('p', { class: 'eyebrow' }, s.words.monthByMonth)),
    st(1, h('h2', { class: 'title' }, s.words.month(s.peakMonth), h('br'), h('span', { class: 'dim' }, s.words.loudestMonth))),
    st(2, h('div', { class: 'chart', role: 'list', 'aria-label': s.words.monthByMonth }, bars)),
    st(3, h('p', { class: 'lede' }, s.words.monthAlone(s.byMonth[s.peakMonth]))));
}

function topArtist(s) {
  const a = s.topArtists[0];
  if (!a) return null;
  const el = frame('hero', a.colors,
    st(0, h('p', { class: 'eyebrow' }, s.words.topArtist)),
    st(1, h('div', { class: 'hero-art' }, h('div', { class: 'ring' }), img(a.cover, 'round', a.name))),
    st(2, h('h2', { class: 'name' }, a.name)),
    st(3, h('div', { class: 'chips' },
      h('span', { class: 'chip' }, strong(s.words.plays(a.plays), s.words.number(a.plays))),
      h('span', { class: 'chip' }, strong(s.words.hours(a.ms / 3600000), s.words.number(Math.round(a.ms / 3600000)))),
      h('span', { class: 'chip' }, strong(s.words.shareOfYear(a.share), s.words.percent(a.share))))));
  el.querySelector('.bg').append(h('div', { class: 'kinetic' },
    marquee(a.name.toUpperCase(), 'big'), marquee(a.name.toUpperCase(), 'big', true), marquee(a.name.toUpperCase(), 'big')));
  return el;
}

function rankList(items, kind, sub) {
  return h('ol', { class: `rank rank-${kind}` }, items.map((it, i) => st(i + 2, h('li', {},
    h('span', { class: 'num' }, String(i + 1)),
    img(it.cover, kind === 'artists' ? 'thumb round' : 'thumb', ''),
    h('span', { class: 'meta' }, h('span', { class: 'n' }, it.name), h('span', { class: 's' }, sub(it))),
  ))));
}

function topArtists(s) {
  return frame('list', s.topArtists[1]?.colors || s.topArtists[0]?.colors,
    st(0, h('p', { class: 'eyebrow' }, s.words.topFive)),
    st(1, rgbText('h2', 'title', s.words.artists)),
    rankList(s.topArtists, 'artists', a => s.words.plays(a.plays)));
}

function topAlbums(s) {
  const [first, ...rest] = s.topAlbums;
  if (!first) return null;
  return frame('albums', first.colors,
    st(0, h('p', { class: 'eyebrow' }, s.words.topAlbums)),
    st(1, h('div', { class: 'album-hero' }, img(first.cover, 'cover', first.name),
      h('div', { class: 'album-hero-meta' }, h('span', { class: 'badge' }, '#1'),
        h('span', { class: 'n' }, first.name), h('span', { class: 's' }, `${first.artist} · ${s.words.plays(first.plays)}`)))),
    h('ol', { class: 'rank rank-albums', start: '2' }, rest.map((it, i) => st(i + 2, h('li', {},
      h('span', { class: 'num' }, String(i + 2)), img(it.cover, 'thumb', ''),
      h('span', { class: 'meta' }, h('span', { class: 'n' }, it.name), h('span', { class: 's' }, `${it.artist} · ${s.words.number(it.plays)}`)))))));
}

function topTracks(s) {
  return frame('list', s.topTracks[0]?.colors,
    st(0, h('p', { class: 'eyebrow' }, s.words.topFive)),
    st(1, rgbText('h2', 'title', s.words.songs)),
    rankList(s.topTracks, 'tracks', t => `${s.words.plays(t.plays)} · ${t.artist}`));
}

function habits(s) {
  const peakDay = s.byWeekday.indexOf(Math.max(...s.byWeekday));
  const tiles = [
    [s.words.peakHour, s.words.hour(s.peakHour), s.words.plays(s.byHour[s.peakHour])],
    [s.words.favouriteDay, s.words.weekday(peakDay), s.words.plays(s.byWeekday[peakDay])],
    [s.words.streak, s.words.days(s.streak), s.words.streakBody],
    s.biggestDay && [s.words.biggestDay, s.words.date(s.biggestDay[0]), s.words.plays(s.biggestDay[1])],
  ].filter(Boolean);
  return frame('habits', s.topAlbums[1]?.colors || s.topAlbums[0]?.colors,
    st(0, h('p', { class: 'eyebrow' }, s.words.howYouListened)),
    st(1, rgbText('h2', 'title', s.words.habits)),
    h('div', { class: 'tiles', style: { '--tv': `${Math.min(6.2, 29 / (Math.max(...tiles.map(t => String(t[1]).length)) * 0.8)).toFixed(2)}cqw` } }, tiles.map(([k, v, sub], i) => st(i + 2, h('div', { class: 'tile' },
      h('span', { class: 'k' }, k), h('span', { class: 'v' }, v), h('span', { class: 's' }, sub))))),
    s.onRepeat ? st(6, h('p', { class: 'lede' }, strong(s.words.onRepeat(s.onRepeat), s.onRepeat.name))) : null);
}

function persona(s) {
  const p = s.personality;
  // A long word in some languages: as big as fits (15cqw at most).
  const longest = Math.max(...p.name.split(/\s+/).map(word => word.length));
  const name = rgbText('h2', 'mega persona-name', p.name);
  name.style.setProperty('font-size', `${Math.min(15, 112 / longest).toFixed(2)}cqw`);
  const el = frame('persona', s.topArtists[0]?.colors,
    st(0, h('p', { class: 'eyebrow' }, s.words.personality)),
    st(1, name),
    st(2, h('p', { class: 'lede' }, p.text)));
  return el;
}

function summary(s, onShare) {
  const preview = h('img', { class: 'share-preview', alt: s.words.cardAlt });
  const fmtBtns = ['story', 'square'].map(f => h('button', {
    class: `seg${f === 'story' ? ' on' : ''}`, type: 'button', 'data-format': f,
    onclick: e => {
      e.stopPropagation();
      fmtBtns.forEach(b => b.classList.toggle('on', b === e.currentTarget));
      onShare('preview', f, preview);
    },
  }, f === 'story' ? s.words.formatStory : s.words.formatSquare));
  const current = () => fmtBtns.find(b => b.classList.contains('on')).dataset.format;
  const el = frame('summary', s.topArtists[0]?.colors,
    st(0, h('p', { class: 'eyebrow' }, s.words.thatWas)),
    st(1, h('div', { class: 'preview-wrap' }, preview)),
    st(2, h('div', { class: 'share-controls', onclick: e => e.stopPropagation(), onpointerdown: e => e.stopPropagation() },
      h('div', { class: 'segmented' }, fmtBtns),
      h('div', { class: 'actions' },
        h('button', { class: 'btn primary', type: 'button', onclick: () => onShare('download', current()) }, s.words.saveImage),
        navigator.canShare ? h('button', { class: 'btn', type: 'button', onclick: () => onShare('share', current()) }, s.words.share) : null,
        h('button', { class: 'btn ghost', type: 'button', onclick: () => onShare('replay') }, s.words.replay)))));
  el.append(h('p', { class: 'credit' }, s.words.credit));
  el.dataset.noauto = '1';
  queueMicrotask(() => onShare('preview', 'story', preview));
  return el;
}

export function buildSlides(s, onShare) {
  return [intro(s), minutes(s), months(s), topArtist(s), topArtists(s), topAlbums(s), topTracks(s), habits(s), persona(s), summary(s, onShare)]
    .filter(Boolean);
}

// Story player: progress bars, tap left/right, arrows, hold to pause, auto-advance.
export function playStory(root, slides, { duration = 7000, words } = {}) {
  root.replaceChildren();
  const bars = h('div', { class: 'progress' }, slides.map(() => h('span', {}, h('i'))));
  const stage = h('div', { class: 'stage' }, slides);
  const prev = h('button', { class: 'nav prev', type: 'button', 'aria-label': words.previous });
  const next = h('button', { class: 'nav next', type: 'button', 'aria-label': words.next });
  const osdLeft = h('span', { class: 'osd-mode' });
  const osdRight = h('span', { class: 'osd-count' });
  const osd = h('div', { class: 'osd', 'aria-hidden': 'true' }, osdLeft, osdRight);
  root.append(h('div', { class: 'frame' }, stage, bars, osd, prev, next));

  let idx = -1, timer = 0, started = 0, elapsed = 0, paused = false, raf = 0;

  function show(i) {
    i = Math.max(0, Math.min(slides.length - 1, i));
    if (i === idx) return;
    const back = i < idx;
    idx = i;
    root.classList.toggle('at-end', i === slides.length - 1);
    osdLeft.textContent = back ? '◀◀ REW' : '▶ PLAY';
    osdRight.textContent = `${String(i + 1).padStart(2, '0')} / ${String(slides.length).padStart(2, '0')}`;
    const sl = slides[i];
    sl.classList.remove('glitch'); void sl.offsetWidth; sl.classList.add('glitch');
    clearTimeout(sl._g); sl._g = setTimeout(() => sl.classList.remove('glitch'), 500);
    slides.forEach((sl, j) => { sl.classList.toggle('active', j === i); sl.setAttribute('aria-hidden', j !== i); });
    [...bars.children].forEach((b, j) => {
      b.classList.toggle('done', j < i);
      b.firstChild.style.setProperty('--p', j < i ? 1 : 0);
    });
    runCounters(slides[i]);
    elapsed = 0; started = performance.now();
    cancelAnimationFrame(raf); tick();
  }

  function tick() {
    raf = requestAnimationFrame(tick);
    if (paused || slides[idx].dataset.noauto) return;
    const p = Math.min(1, (elapsed + performance.now() - started) / duration);
    bars.children[idx].firstChild.style.setProperty('--p', p.toFixed(4));
    if (p >= 1 && idx < slides.length - 1) show(idx + 1);
  }

  const pause = () => { if (!paused) { paused = true; elapsed += performance.now() - started; root.classList.add('paused'); } };
  const resume = () => { if (paused) { paused = false; started = performance.now(); root.classList.remove('paused'); } };

  let downAt = 0;
  for (const [btn, step] of [[prev, -1], [next, 1]]) {
    btn.addEventListener('pointerdown', () => { downAt = performance.now(); clearTimeout(timer); timer = setTimeout(pause, 220); });
    btn.addEventListener('pointerup', () => {
      clearTimeout(timer);
      const wasHold = performance.now() - downAt > 220;
      resume();
      if (!wasHold) show(idx + step);
    });
    btn.addEventListener('pointerleave', () => { clearTimeout(timer); resume(); });
    btn.addEventListener('click', e => { if (e.detail === 0) show(idx + step); }); // keyboard activation
  }
  const onVisibility = () => document.hidden ? pause() : resume();
  document.addEventListener('visibilitychange', onVisibility);

  show(0);
  return {
    show,
    step: by => show(idx + by),
    toggle: () => paused ? resume() : pause(),
    destroy() { cancelAnimationFrame(raf); clearTimeout(timer); document.removeEventListener('visibilitychange', onVisibility); },
  };
}

function runCounters(slide) {
  for (const el of slide.querySelectorAll('.count')) {
    const target = +el.dataset.target, t0 = performance.now(), dur = 1600;
    const step = now => {
      const p = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - p, 4);
      el.textContent = el._fmt(Math.round(target * e));
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }
}
