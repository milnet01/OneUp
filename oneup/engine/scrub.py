"""Hiding secrets in text that leaves the command that printed it.

Two readers. The window's Copy diagnostics bundle is written to be pasted in public
(security.md §7.4), and hides the user's own names on top of this. The system service
writes a root command's error output to the journal (§7.3, ONEUP-0448), where the
user's names are no secret but a repository's credentials still are.
"""
from __future__ import annotations

import re

HIDDEN = "<hidden>"

# `scheme://user:password@` or `scheme://user@`: everything between the scheme and
# the last @ before the path is the login, whatever it holds. A password may hold an
# @ itself, and stopping at the first one left its tail in view (ONEUP-0476).
_URL_LOGIN = re.compile(r"(\b[a-z][a-z0-9+.-]*://)[^\s/]+@", re.IGNORECASE)
# A URL's whole query string, not named parameters: an SCC repository URL is
# `...?<token>`, with no name to match on (ONEUP-0450).
_URL_QUERY = re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s?#]*\?)[^\s#'\"<>]+", re.IGNORECASE)
_AUTHORIZATION = re.compile(r"(\bAuthorization:[ \t]*)[^\r\n]+", re.IGNORECASE)
_BEARER = re.compile(r"(\bBearer[ \t]+)[^\s'\"]+", re.IGNORECASE)
# To the END line, or to the end of the text when a trim cut the END line off.
_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)",
    re.DOTALL)


def safe_cut(text: str, at: int) -> int:
    """The latest place at or before `at` to cut `text` so that `secrets` still hides
    everything after it: the start of the line, or of the private key block that line is
    in. Every other pattern above stays on one line; one that did not would need its own
    case here."""
    at = text.rfind("\n", 0, at) + 1
    for block in _PRIVATE_KEY.finditer(text):
        if block.start() < at < block.end():
            return block.start()
    return at


def secrets(text: str) -> str:
    """Hide URL logins and query strings, Authorization and Bearer values, and private
    key blocks."""
    text = _PRIVATE_KEY.sub("<private key hidden>", text)
    text = _URL_LOGIN.sub(r"\1<login>@", text)
    text = _URL_QUERY.sub(rf"\1{HIDDEN}", text)
    text = _AUTHORIZATION.sub(rf"\1{HIDDEN}", text)
    return _BEARER.sub(rf"\1{HIDDEN}", text)
