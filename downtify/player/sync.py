"""Synchronized playback groups: several of a user's own players play
the same song together, one of them (the leader) giving the tempo.

Groups live in memory only, one per user. A group is ``{id, leader,
members}``: ``leader`` and each member are ``{id, player}`` (the session
id of ``GET /api/playback/sessions`` and the id the player reports
itself as), and ``members`` includes the leader, first, then the others
in the order they were asked for. When the leader goes (it stops, it
leaves, it isn't one of the user's players any more) the first member
after it takes over and the music goes on: a *handover*. The group ends
only when fewer than two members are left.

A song ending or changing must never end a group, so the departures are
slow where a player briefly drops out: a leader that reports ``stopped``
is given :data:`LEADER_GRACE` seconds to report again (a new song starts
that way) before the group is handed over, and a follower that stops
stays a member until it leaves or has been gone from ``NowPlaying`` for
the time a silent player takes to expire. The device a user touches
leads: :meth:`SyncGroups.take` gives it the lead at once.

Groups also form by themselves: a device that is present (see
:mod:`downtify.player.presence`) with ``auto_sync`` is a candidate. When
one of a user's players starts playing while another candidate is
present, :meth:`SyncGroups.auto_join` makes a group (or lets that player
lead the one there is) and adds the candidates that aren't in it; a
device that connects later is added by :meth:`SyncGroups.announce`. A
member needn't play: a present device is a member under its presence id.
"""

from __future__ import annotations

import copy
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

from downtify.auth.activity import NOW_PLAYING_TIMEOUT
from downtify.player.presence import Presence, device_key
from downtify.player.presence import member_id as presence_id

#: A group needs at least this many distinct devices.
MIN_DEVICES = 2
#: A leader silent for this long (seconds) while playing may be replaced
#: by a member that asks (``POST /api/playback/sync/lead``).
LEADER_SILENCE = 4.0
#: A leader that said ``stopped`` keeps the lead this long (seconds)
#: unless it reports again: changing song, or the end of one, is a stop
#: followed by a new report.
LEADER_GRACE = 5.0
#: A leader paused for this long (seconds), or gone, is a forgotten
#: device: whoever presses play elsewhere becomes the only one to sound.
FORGOTTEN_AFTER = 600.0


class SyncError(ValueError):
    """A group that can't be made or changed."""


class UnknownPlayer(SyncError):
    """An id that isn't one of the user's players (or of the group)."""


class TooFewPlayers(SyncError):
    """Fewer than two distinct devices."""


class NoOutput(SyncError):
    """A request for no device to sound at all."""


class LeaderStillThere(SyncError):
    """The leader is still giving the tempo: nobody may take over."""


@dataclass
class Outcome:
    """What an access to a group found: the group now (a copy, ``None``
    when there is none), whether it just changed (*changed*: say so to
    the user's sockets) and, after a change of leader, the *handover*
    ``{from, queue, state, reason}`` (*reason*: ``gone``, ``leave``,
    ``take``, ``claim`` or ``output``)."""

    group: Optional[dict[str, Any]]
    changed: bool = False
    handover: Optional[dict[str, Any]] = None
    #: Seconds until a pending departure (a leader that stopped) is
    #: settled: look again then.
    retry_in: Optional[float] = None


def _clock() -> float:
    return time.monotonic()


def _member(session: dict[str, Any], output: bool = True) -> dict[str, Any]:
    member = {
        'id': session['id'],
        'player': session['player'],
        'output': output,
    }
    if 'client_id' in session:
        # A present socket: remember which device it is, so that once its
        # socket is gone the same browser's next socket still replaces it.
        member['key'] = device_key(session)
    return member


def _copy(group: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if group is None:
        return None
    members = [_public(m) for m in group['members']]
    leader = next(
        (m for m in members if m['id'] == group['leader']['id']),
        _public(group['leader']),
    )
    return {'id': group['id'], 'leader': dict(leader), 'members': members}


def _public(member: dict[str, Any]) -> dict[str, Any]:
    """A member as clients see it (without the device key kept to
    recognise a returning browser)."""

    return {k: v for k, v in member.items() if k != 'key'}


def _take(
    user_id: int,
    group: dict[str, Any],
    mid: str,
    now_playing: Any,
    sole: bool = False,
    reason: str = 'take',
) -> dict[str, Any]:
    """Make member *mid* the leader. Returns the *handover* the new
    leader carries on from: ``{from, queue, state, reason}``."""

    new = next(m for m in group['members'] if m['id'] == mid)
    # The leader always sounds; *sole* silences everyone else.
    new['output'] = True
    if sole:
        for m in group['members']:
            m['output'] = m['id'] == mid
    old = next(
        (m for m in group['members'] if m['id'] == group['leader']['id']),
        group['leader'],
    )
    handover = {
        'from': old['id'],
        'queue': copy.deepcopy(group['queue']),
        'state': copy.deepcopy(group['last_state']),
        'reason': reason,
    }
    group['leader'] = dict(new)
    group['members'] = [
        dict(new),
        dict(old),
        *(
            m
            for m in group['members']
            if m['id'] not in {new['id'], old['id']}
        ),
    ]
    group['last_state'] = None
    group['last_at'] = _clock()
    group['quiet_since'] = None
    group['queue'] = None
    group['queue_at'] = 0.0
    # A device that plays nothing yet gets the grace to start.
    group['stopped_at'] = (
        None if now_playing.session(user_id, mid) is not None else _clock()
    )
    group['absent'] = {}
    return handover


#: What a present device's rank says: it plays nothing, is paused, plays.
RANK_PAUSED = 1
RANK_PLAYING = 2


def _rank(user_id: int, now_playing: Any) -> Callable[[dict[str, Any]], int]:
    def rank(entry: dict[str, Any]) -> int:
        session = now_playing.session(user_id, entry['id'])
        if session is None:
            return 0
        return RANK_PAUSED if session['paused'] else RANK_PLAYING

    return rank


def _leader_quiet(
    group: dict[str, Any], now_playing: Any, user_id: int
) -> bool:
    """The leader isn't giving the tempo: paused, silent or gone."""

    if group['stopped_at'] is not None:
        return False
    session = now_playing.session(user_id, group['leader']['id'])
    if session is None or session['paused']:
        return True
    state = group['last_state']
    return state is None or (
        not state.get('playing')
        or _clock() - group['last_at'] > LEADER_SILENCE
    )


def _forgotten(group: dict[str, Any], now_playing: Any, user_id: int) -> bool:
    """The leader is paused for more than :data:`FORGOTTEN_AFTER`
    seconds or is no longer one of the user's players."""

    if now_playing.session(user_id, group['leader']['id']) is None:
        return True
    since = group.get('quiet_since')
    return since is not None and _clock() - since > FORGOTTEN_AFTER


class SyncGroups:
    """The active group of each user. Thread-safe."""

    def __init__(self, presence: Optional[Presence] = None) -> None:
        self.presence = presence if presence is not None else Presence()
        self._lock = threading.Lock()
        # user_id -> {id, leader, members, last_state, last_at, queue,
        # queue_at}
        self._groups: dict[int, dict[str, Any]] = {}

    # -- takeover (lock held) ----------------------------------------

    def _alive(self, user_id: int, mid: str, now_playing: Any) -> bool:
        """A member is there while it plays or its socket is present."""

        return now_playing.session(
            user_id, mid
        ) is not None or self.presence.has(user_id, mid)

    def _handover(
        self,
        user_id: int,
        group: dict[str, Any],
        now_playing: Any,
        new_leader: Optional[str] = None,
        reason: str = 'gone',
    ) -> Outcome:
        old = group['leader']
        alive = [
            m
            for m in group['members']
            if m['id'] != old['id']
            and self._alive(user_id, m['id'], now_playing)
        ]
        if new_leader is not None:
            alive.sort(key=lambda m: m['id'] != new_leader)
        else:
            # The music goes on where it sounds: a member that sounds
            # takes over before one that follows silently.
            alive.sort(key=lambda m: not m.get('output', True))
        if len(alive) < MIN_DEVICES:
            self._groups.pop(user_id, None)
            return Outcome(None, True)
        alive[0]['output'] = True
        group['leader'] = dict(alive[0])
        group['members'] = alive
        group['quiet_since'] = None
        handover = {
            'from': old['id'],
            'queue': copy.deepcopy(group['queue']),
            'state': copy.deepcopy(group['last_state']),
            'reason': reason,
        }
        group['last_state'] = None
        group['last_at'] = _clock()
        # A successor that plays nothing yet gets the grace to start.
        group['stopped_at'] = (
            None
            if now_playing.session(user_id, alive[0]['id']) is not None
            else _clock()
        )
        group['absent'] = {}
        return Outcome(_copy(group), True, handover)

    def _check(self, user_id: int, now_playing: Any) -> Outcome:
        group = self._groups.get(user_id)
        if group is None:
            return Outcome(None)
        now = _clock()
        leader = group['leader']['id']
        if now_playing.session(user_id, leader) is None:
            stopped_at = group['stopped_at']
            if stopped_at is not None and now - stopped_at < LEADER_GRACE:
                return Outcome(
                    _copy(group), retry_in=LEADER_GRACE - (now - stopped_at)
                )
            return self._handover(user_id, group, now_playing)
        group['stopped_at'] = None
        return self._prune(user_id, group, now_playing, now)

    def _prune(
        self, user_id: int, group: dict[str, Any], now_playing: Any, now: float
    ) -> Outcome:
        """Drop the followers gone from ``NowPlaying`` for as long as a
        silent player takes to expire (a stop alone doesn't remove one)."""

        absent: dict[str, float] = group['absent']
        gone = []
        for member in group['members']:
            if member['id'] == group['leader']['id']:
                continue
            if self._alive(user_id, member['id'], now_playing):
                absent.pop(member['id'], None)
            elif (
                now - absent.setdefault(member['id'], now)
                >= NOW_PLAYING_TIMEOUT
            ):
                gone.append(member['id'])
        if not gone:
            return Outcome(_copy(group))
        group['members'] = [m for m in group['members'] if m['id'] not in gone]
        for member_id in gone:
            absent.pop(member_id, None)
        if len(group['members']) < MIN_DEVICES:
            del self._groups[user_id]
            return Outcome(None, True)
        return Outcome(_copy(group), True)

    # -- reading and changing ----------------------------------------

    def check(self, user_id: int, now_playing: Any) -> Outcome:
        """The user's group, handed over or ended when its leader is
        gone."""

        with self._lock:
            return self._check(user_id, now_playing)

    def get(self, user_id: int, now_playing: Any) -> Optional[dict[str, Any]]:
        return self.check(user_id, now_playing).group

    def create(
        self,
        user_id: int,
        leader: str,
        members: list[str],
        now_playing: Any,
    ) -> dict[str, Any]:
        """Make (or replace) the user's group. Raises
        :class:`UnknownPlayer` for an id that isn't one of their players
        and :class:`TooFewPlayers` for fewer than two devices."""

        known = {e['id']: e for e in self.presence.entries(user_id)} | {
            s['id']: s for s in now_playing.sessions(user_id)
        }
        ids = list(dict.fromkeys([leader, *members]))
        if any(i not in known for i in ids):
            raise UnknownPlayer('No such player')
        if len(ids) < MIN_DEVICES:
            raise TooFewPlayers('A group needs at least two devices')
        group = {
            'id': secrets.token_urlsafe(6),
            'leader': _member(known[leader]),
            'members': [_member(known[i]) for i in ids],
            'last_state': None,
            'last_at': _clock(),
            'queue': None,
            'queue_at': 0.0,
            'stopped_at': None,
            'quiet_since': None,
            'absent': {},
        }
        with self._lock:
            self._groups[user_id] = group
            return _copy(group)  # type: ignore[return-value]

    def leave(self, user_id: int, member_id: str, now_playing: Any) -> Outcome:
        """Remove a member. The leader's leaving hands the group over to
        the next member; the group ends below two members."""

        with self._lock:
            return self._leave(user_id, member_id, now_playing)

    def _leave(self, user_id: int, mid: str, now_playing: Any) -> Outcome:
        outcome = self._check(user_id, now_playing)
        group = self._groups.get(user_id)
        if group is None:
            return outcome
        if mid == group['leader']['id']:
            return self._handover(user_id, group, now_playing, reason='leave')
        before = len(group['members'])
        group['members'] = [m for m in group['members'] if m['id'] != mid]
        if len(group['members']) < MIN_DEVICES:
            del self._groups[user_id]
            return Outcome(None, True, outcome.handover)
        return Outcome(
            _copy(group),
            outcome.changed or len(group['members']) != before,
            outcome.handover,
        )

    def lead(self, user_id: int, member_id: str, now_playing: Any) -> Outcome:
        """A member asks to lead: granted when the leader has relayed
        nothing for :data:`LEADER_SILENCE` seconds while its last state
        said it was playing, or isn't one of the user's players any more.
        Raises :class:`UnknownPlayer` (not in the group) and
        :class:`LeaderStillThere`."""

        with self._lock:
            outcome = self._check(user_id, now_playing)
            group = self._groups.get(user_id)
            if group is None or member_id not in {
                m['id'] for m in group['members']
            }:
                raise UnknownPlayer('Not in the group')
            if outcome.handover is not None:
                return outcome
            if outcome.retry_in is not None:
                # The leader stopped and a member asks: no need to wait.
                return self._handover(
                    user_id, group, now_playing, new_leader=member_id
                )
            state = group['last_state']
            silent = (
                state is not None
                and state.get('playing')
                and _clock() - group['last_at'] > LEADER_SILENCE
            )
            if member_id == group['leader']['id'] or not silent:
                raise LeaderStillThere('The leader is still there')
            return self._handover(
                user_id, group, now_playing, new_leader=member_id
            )

    def take(self, user_id: int, member_id: str, now_playing: Any) -> Outcome:
        """The member the user touched leads from now on, whatever the
        leader does (no silence needed). The old leader stays a member,
        right after the new one. Raises :class:`UnknownPlayer` for an id
        outside the group."""

        with self._lock:
            checked = self._check(user_id, now_playing)
            group = self._groups.get(user_id)
            if group is None or member_id not in {
                m['id'] for m in group['members']
            }:
                raise UnknownPlayer('Not in the group')
            if member_id == group['leader']['id']:
                return Outcome(_copy(group), checked.changed)
            handover = _take(user_id, group, member_id, now_playing)
            return Outcome(_copy(group), True, handover)

    # -- groups that form by themselves ----------------------------------

    def _reconcile(
        self,
        user_id: int,
        group: dict[str, Any],
        candidates: list[dict[str, Any]],
        now_playing: Any,
    ) -> bool:
        """Add the candidates the group lacks; one device is one member,
        so a candidate replaces a non-leading member of its own device.
        Whether the group changed."""

        changed = False
        leader = group['leader']['id']
        for cand in candidates:
            if any(m['id'] == cand['id'] for m in group['members']):
                continue
            key = device_key(cand)
            same = [
                m
                for m in group['members']
                if self._device_of(user_id, m) == key
            ]
            if any(m['id'] == leader for m in same):
                continue
            entry = {
                'id': cand['id'],
                'player': cand['player'],
                'output': bool(same and same[0].get('output', False)),
                'key': key,
            }
            if same:
                at = group['members'].index(same[0])
                group['members'] = [
                    m for m in group['members'] if m not in same
                ]
                group['members'].insert(at, entry)
            else:
                group['members'].append(entry)
            changed = True
        return changed

    def _device_of(self, user_id: int, member: dict[str, str]) -> str:
        entry = self.presence.get(user_id, member['id'])
        if entry is not None:
            return device_key(entry)
        if member.get('key'):
            return member['key']
        device = member['id'].split(':', 1)[0]
        return f'd:{device}' if device else f'c:{member["id"]}'

    def _new_group(
        self,
        user_id: int,
        leader: dict[str, Any],
        candidates: list[dict[str, Any]],
    ) -> dict[str, Any]:
        ordered = [leader] + [c for c in candidates if c['id'] != leader['id']]
        group = {
            'id': secrets.token_urlsafe(6),
            'leader': {'id': leader['id'], 'player': leader['player']},
            'members': [
                {
                    'id': c['id'],
                    'player': c['player'],
                    'output': c['id'] == leader['id'],
                    'key': device_key(c),
                }
                for c in ordered
            ],
            'last_state': None,
            'last_at': _clock(),
            'queue': None,
            'queue_at': 0.0,
            'stopped_at': None,
            'quiet_since': None,
            'absent': {},
        }
        self._groups[user_id] = group
        return group

    def auto_join(self, user_id: int, mid: str, now_playing: Any) -> Outcome:
        """The player *mid* started playing. When it is a present device
        with ``auto_sync`` and another one is present too: make a group
        led by it, or - a group being there - let it lead (a follower
        only when its leader is quiet: it may just be obeying) and add
        the candidates missing from it."""

        with self._lock:
            checked = self._check(user_id, now_playing)
            me = self.presence.get(user_id, mid)
            if me is None or not me['auto_sync']:
                return checked
            cands = self.presence.candidates(
                user_id, _rank(user_id, now_playing)
            )
            group = self._groups.get(user_id)
            if group is None:
                if len(cands) < MIN_DEVICES or me['id'] not in {
                    c['id'] for c in cands
                }:
                    return Outcome(None, checked.changed, checked.handover)
                group = self._new_group(user_id, me, cands)
                return Outcome(_copy(group), True)
            changed = self._reconcile(user_id, group, cands, now_playing)
            took = False
            member = any(m['id'] == mid for m in group['members'])
            if member and mid != group['leader']['id']:
                took = _leader_quiet(group, now_playing, user_id)
            elif not member and any(c['id'] == mid for c in cands):
                took = True
            if took:
                if not member:
                    group['members'].append({
                        'id': me['id'],
                        'player': me['player'],
                        'output': True,
                        'key': device_key(me),
                    })
                _take(
                    user_id,
                    group,
                    mid,
                    now_playing,
                    sole=_forgotten(group, now_playing, user_id),
                )
            handover = None if took else checked.handover
            return Outcome(
                _copy(group), changed or took or checked.changed, handover
            )

    def announce(
        self,
        user_id: int,
        client_id: str,
        device_id: str,
        auto_sync: bool,
        browser: str,
        now_playing: Any,
        label: str = '',
        volume: Optional[float] = None,
    ) -> tuple[bool, Outcome]:
        """A socket says it is there. Returns whether the present
        devices changed and what that did to the group: a device turned
        ``auto_sync`` off leaves it; one with it on is added to a group
        there is, or, if one of the present devices plays, starts one
        with that device leading."""

        changed = self.presence.announce(
            user_id, client_id, device_id, auto_sync, browser, label, volume
        )
        mid = presence_id(device_id, client_id)
        with self._lock:
            outcome = self._check(user_id, now_playing)
            group = self._groups.get(user_id)
            if not auto_sync:
                if group is not None and any(
                    m['id'] == mid for m in group['members']
                ):
                    return changed, self._leave(user_id, mid, now_playing)
                return changed, outcome
            cands = self.presence.candidates(
                user_id, _rank(user_id, now_playing)
            )
            if group is not None:
                if self._reconcile(user_id, group, cands, now_playing):
                    return changed, Outcome(
                        _copy(group), True, outcome.handover
                    )
                return changed, outcome
            playing = [
                c
                for c in cands
                if _rank(user_id, now_playing)(c) == RANK_PLAYING
            ]
            if playing and len(cands) >= MIN_DEVICES:
                group = self._new_group(user_id, playing[0], cands)
                return changed, Outcome(_copy(group), True)
            return changed, outcome

    def set_output(self, user_id: int, ids: Any, now_playing: Any) -> Outcome:
        """Only the members in *ids* (a list of member ids, or ``'all'``)
        sound. The leader always sounds: when it isn't among them the
        first of them leads. Raises :class:`UnknownPlayer` for an id
        outside the group and :class:`NoOutput` for none at all."""

        with self._lock:
            checked = self._check(user_id, now_playing)
            group = self._groups.get(user_id)
            if group is None:
                raise UnknownPlayer('No group')
            known = [m['id'] for m in group['members']]
            wanted = known if ids == 'all' else list(dict.fromkeys(ids))
            if not wanted:
                raise NoOutput('No device would sound')
            if any(i not in known for i in wanted):
                raise UnknownPlayer('Not in the group')
            changed = checked.changed
            for m in group['members']:
                sounds = m['id'] in wanted
                if m.get('output') is not sounds:
                    m['output'] = sounds
                    changed = True
            if group['leader']['id'] not in wanted:
                first = next(i for i in known if i in wanted)
                handover = _take(
                    user_id, group, first, now_playing, reason='output'
                )
                changed = True
                return Outcome(_copy(group), changed, handover)
            return Outcome(_copy(group), changed)

    def claim(self, user_id: int, member_id: str, now_playing: Any) -> Outcome:
        """A member the user pressed play on asks to lead and be the only
        one to sound. Granted only when the leader is a forgotten device
        (paused for over :data:`FORGOTTEN_AFTER` seconds, or gone);
        :class:`LeaderStillThere` otherwise, :class:`UnknownPlayer` for an
        id outside the group."""

        with self._lock:
            self._check(user_id, now_playing)
            group = self._groups.get(user_id)
            if group is None or member_id not in {
                m['id'] for m in group['members']
            }:
                raise UnknownPlayer('Not in the group')
            if not _forgotten(group, now_playing, user_id):
                raise LeaderStillThere('The leader is still there')
            handover = _take(
                user_id,
                group,
                member_id,
                now_playing,
                sole=True,
                reason='claim',
            )
            return Outcome(_copy(group), True, handover)

    def note_report(self, user_id: int, member_id: str, state: str) -> None:
        """A player reported: a leader's pause starts the time it is
        counted forgotten from, its playing ends it."""

        with self._lock:
            group = self._groups.get(user_id)
            if group is None or group['leader']['id'] != member_id:
                return
            if state == 'playing':
                group['quiet_since'] = None
            elif group.get('quiet_since') is None:
                group['quiet_since'] = _clock()

    def note_stopped(self, user_id: int, member_id: str) -> None:
        """A player reported ``stopped``. A leader's stop starts its
        grace period; a follower's changes nothing (it stays a member)."""

        with self._lock:
            group = self._groups.get(user_id)
            if group is not None and group['leader']['id'] == member_id:
                group['stopped_at'] = _clock()

    def end(self, user_id: int) -> None:
        with self._lock:
            self._groups.pop(user_id, None)

    # -- what the leader sends -----------------------------------------

    def note_state(
        self, user_id: int, group_id: str, state: dict[str, Any]
    ) -> None:
        """Keep the leader's latest relayed state and when it came."""

        with self._lock:
            group = self._groups.get(user_id)
            if group is not None and group['id'] == group_id:
                group['last_state'] = state
                group['last_at'] = _clock()
                if state.get('playing'):
                    group['quiet_since'] = None
                elif group.get('quiet_since') is None:
                    group['quiet_since'] = _clock()

    def set_queue(
        self,
        user_id: int,
        group_id: str,
        queue: Optional[dict[str, Any]],
    ) -> None:
        """Keep the leader's queue (what a successor will load)."""

        with self._lock:
            group = self._groups.get(user_id)
            if group is not None and group['id'] == group_id:
                group['queue'] = queue
                group['queue_at'] = _clock()

    def last_state(
        self, user_id: int, group_id: str
    ) -> Optional[dict[str, Any]]:
        """The leader's latest relayed ``sync_state`` (a copy), for a
        device that was just added and has heard none."""

        with self._lock:
            group = self._groups.get(user_id)
            if group is None or group['id'] != group_id:
                return None
            state = group['last_state']
            return copy.deepcopy(state) if state else None

    def queue_age(self, user_id: int, group_id: str) -> Optional[float]:
        """Seconds since the queue was kept (``inf`` if never), or
        ``None`` when *group_id* isn't the user's group."""

        with self._lock:
            group = self._groups.get(user_id)
            if group is None or group['id'] != group_id:
                return None
            if group['queue'] is None:
                return float('inf')
            return _clock() - group['queue_at']
