# Rewind

The slides of **Your year in music**'s story come from
[Rewind](https://github.com/giomustcode/navidrome-rewind) (MIT, see
`LICENSE`), changed as little as possible so its updates still merge:

- `style.css` is Rewind's own file, untouched. `YearStory.vue` puts it in a
  shadow root, so it styles nothing else, and adds Downtify's fonts.
- `slides.js` takes its texts from `s.words` (`src/lib/yearStory.js`) and
  leaves the keyboard to `YearStory.vue`.
- `covers.js` can try several pictures for one item; `util.js` gained
  `strong`.

`UPSTREAM.json` names the commit these files were taken from.
`python tools/sync_rewind.py` merges what changed since into them; the
**Rewind updates** workflow does it weekly and opens a pull request.
Prettier leaves this folder alone (`.prettierignore`), or every update
would conflict.
