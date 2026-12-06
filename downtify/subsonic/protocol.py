"""The Subsonic wire format: the response envelope, errors, and XML, JSON
and JSONP output.

Answers are built as plain dicts the way the JSON format has them
(``{"album": [{...}, ...]}``) and turned into XML by one rule: a scalar
is an attribute, a dict is a child element, a list is that element
repeated, and a ``value`` key is the element's text (``<lyrics>``).
"""

from __future__ import annotations

import json
import re
from typing import Any, Optional
from xml.sax.saxutils import escape, quoteattr

from downtify import __version__

#: The Subsonic API version answered.
API_VERSION = '1.16.1'
SERVER_TYPE = 'downtify'
XML_NAMESPACE = 'http://subsonic.org/restapi'

# Error codes (subsonic.org/pages/api.jsp, opensubsonic.github.io).
GENERIC = 0
MISSING_PARAMETER = 10
CLIENT_TOO_OLD = 20
WRONG_CREDENTIALS = 40
TOKEN_NOT_SUPPORTED = 41
AUTH_NOT_SUPPORTED = 42
CONFLICTING_AUTH = 43
INVALID_API_KEY = 44
NOT_AUTHORIZED = 50
NOT_FOUND = 70

_CALLBACK_RE = re.compile(r'^[A-Za-z_$][A-Za-z0-9_$.]{0,63}$')


class SubsonicError(Exception):
    """An error answered as ``status="failed"`` with its code."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def missing(name: str) -> SubsonicError:
    return SubsonicError(
        MISSING_PARAMETER, f'Required parameter is missing: {name}'
    )


def not_found(what: str = 'Item') -> SubsonicError:
    return SubsonicError(NOT_FOUND, f'{what} not found')


def envelope(
    payload: Optional[dict[str, Any]] = None,
    error: Optional[SubsonicError] = None,
) -> dict[str, Any]:
    """The ``subsonic-response`` object of an answer."""

    body: dict[str, Any] = {
        'status': 'failed' if error else 'ok',
        'version': API_VERSION,
        'type': SERVER_TYPE,
        'serverVersion': __version__,
        'openSubsonic': True,
    }
    if error is not None:
        body['error'] = {'code': error.code, 'message': error.message}
    elif payload:
        body.update(payload)
    return {'subsonic-response': body}


def _scalar(value: Any) -> str:
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _element(name: str, value: Any, out: list[str]) -> None:
    if isinstance(value, list):
        for item in value:
            _element(name, item, out)
        return
    if not isinstance(value, dict):
        out.append(f'<{name}>{escape(_scalar(value))}</{name}>')
        return
    attrs: list[str] = []
    children: list[tuple[str, Any]] = []
    text: Optional[str] = None
    for key, item in value.items():
        if item is None:
            continue
        if key == 'value' and not isinstance(item, (dict, list)):
            text = _scalar(item)
        elif isinstance(item, (dict, list)):
            children.append((key, item))
        else:
            attrs.append(f' {key}={quoteattr(_scalar(item))}')
    opening = f'<{name}{"".join(attrs)}'
    if not children and text is None:
        out.append(opening + '/>')
        return
    out.append(opening + '>')
    if text is not None:
        out.append(escape(text))
    for key, item in children:
        _element(key, item, out)
    out.append(f'</{name}>')


def to_xml(document: dict[str, Any]) -> str:
    body = dict(document['subsonic-response'])
    body['xmlns'] = XML_NAMESPACE
    out = ['<?xml version="1.0" encoding="UTF-8"?>']
    # The namespace goes first, as in Subsonic's own answers.
    _element(
        'subsonic-response',
        {'xmlns': body.pop('xmlns'), **body},
        out,
    )
    return ''.join(out)


def render(
    document: dict[str, Any], fmt: str = 'xml', callback: str = ''
) -> tuple[bytes, str]:
    """``(body, media type)`` of *document* in format *fmt*: ``xml``
    (the default), ``json``, or ``jsonp`` with *callback*."""

    fmt = (fmt or 'xml').lower()
    if fmt == 'json':
        return (
            json.dumps(document, ensure_ascii=False).encode(),
            'application/json',
        )
    if fmt == 'jsonp':
        name = callback if _CALLBACK_RE.fullmatch(callback or '') else ''
        data = json.dumps(document, ensure_ascii=False)
        return (
            f'{name or "callback"}({data});'.encode(),
            'application/javascript',
        )
    return to_xml(document).encode(), 'text/xml; charset=utf-8'
