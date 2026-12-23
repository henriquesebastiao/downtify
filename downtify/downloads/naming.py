"""How a name becomes a file or folder name - and, from that, when two names
are "the same name on disk".

A leaf module (it imports nothing from Downtify) so that both the
downloader, which writes the files, and the code that looks an artist up by
name on a streaming service can use the one rule without importing each
other.

Downloads store ``AC/DC`` as ``ACDC``: the characters a file name can't hold
are dropped. The library then takes an artist's name from the audio tag and,
for a track without one, from that file name - so the same artist can turn up
as ``AC/DC`` or as ``ACDC``. Matching a name against a service's search
results by :func:`file_name_key` treats both as the same, since to the disk
they are.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

_INVALID_FS_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_WHITESPACE = re.compile(r'\s+')
# "Song (Remastered 2011)", "Song [Live]", "Song - Radio Edit": the part a
# title match ignores.
_TITLE_EXTRAS = re.compile(r'\s*(?:[(\[].*?[)\]]|\s-\s.*)$')

#: The longest file or folder name Linux allows. It counts bytes: a letter
#: is one in English, two in Greek or Russian and three in Hindi.
NAME_BYTES = 255
#: The longest file name without its extension (``.flac``).
STEM_BYTES = 250
#: What a longer name is shortened to: working files add to a name, yt-dlp's
#: the most (``.downtify-upgrade.webm.part-Frag1234.part``).
SHORT_BYTES = 200
#: The end of a shortened name: `` [1a2b3c4d]``.
MARK_BYTES = 11
_JOINER = '\u200d'


def _without_invalid_chars(text: str) -> str:
    return _INVALID_FS_CHARS.sub('', text or '').strip().strip('.')


def clean_name(text: str) -> str:
    """*text* without the characters a file name can't hold and without
    surrounding whitespace and dots; ``'unknown'`` when nothing is left. As
    long as *text* is: for a part of a name."""

    return _without_invalid_chars(text) or 'unknown'


def sanitize_file_name(text: str) -> str:
    """*text* as a single file or folder name: :func:`clean_name`,
    shortened when it is longer than a name may be."""

    return shorten_name(clean_name(text), limit=NAME_BYTES)


def name_bytes(name: str) -> int:
    return len(name.encode('utf-8', 'surrogatepass'))


def _cut(text: str, room: int) -> str:
    """The start of *text* that fits in *room* bytes, without half a
    letter at the end: a vowel sign, an accent or a joined emoji stays with
    the letter before it or goes with it."""

    kept = text.encode('utf-8', 'surrogatepass')[:room].decode(
        'utf-8', 'ignore'
    )
    end = len(kept)
    while 0 < end < len(text) and (
        unicodedata.category(text[end]).startswith('M')
        or _JOINER in text[end - 1 : end + 1]
    ):
        end -= 1
    return (text[:end] or kept).rstrip(' .')


def shorten_name(
    name: str, *, limit: int = STEM_BYTES, of: str | None = None
) -> str:
    """*name*, or when it has more than *limit* bytes a shorter one: its
    start and a code made from all of it, so two long names that start
    alike stay two names. The same name always gives the same one, in any
    case.

    *of* is the whole name when *name* is already a shorter form of it.
    """

    whole = name if of is None else of
    if name_bytes(whole) <= limit:
        return whole
    code = hashlib.sha256(
        whole.casefold().encode('utf-8', 'surrogatepass')
    ).hexdigest()[:8]
    return f'{_cut(name, SHORT_BYTES - MARK_BYTES)} [{code}]'


def temporary_name(name: str, ending: str) -> str:
    """The hidden name a file is written under until it is complete:
    ``.<name><ending>``, with *name* shortened when that is too long."""

    room = NAME_BYTES - name_bytes(f'.{ending}')
    return f'.{shorten_name(name, limit=room)}{ending}'


def file_name_key(name: str) -> str:
    """*name* reduced to what the disk keeps of it, for comparing names:
    ``'AC/DC'`` and ``'ACDC'`` give the same key, as do ``'*NSYNC'`` and
    ``'NSYNC'`` or ``'M.I.A.'`` and ``'M.I.A'``. Case and runs of spaces
    are ignored too.

    Empty when nothing is left of *name* (``'???'``) - unlike
    :func:`sanitize_file_name` there is no ``'unknown'`` stand-in, so two
    such names can't be mistaken for each other or for a real one; callers
    should not match on an empty key.
    """

    return _WHITESPACE.sub(' ', _without_invalid_chars(name)).casefold()


def title_key(title: str) -> str:
    """A song or album title as a title match compares it: its
    :func:`file_name_key`, without trailing ``(…)``/``[…]`` parts or a
    `` - …`` suffix - so ``Dummy (Deluxe Edition)``, ``Roads - Live`` and
    ``Glory Box [Remastered]`` match ``Dummy``, ``Roads`` and ``Glory Box``.
    """

    text = str(title or '').strip()
    while True:
        trimmed = _TITLE_EXTRAS.sub('', text).strip()
        if trimmed == text or not trimmed:
            break
        text = trimmed
    return file_name_key(text)
