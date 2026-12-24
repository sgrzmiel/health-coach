"""Request-scoped language (pl | en). Stored data and internal codes stay language-independent.

`tr(pl, en)` picks between two inline strings; `t(pl)` translates a known static or stored
catalogue string (unknown text, e.g. anything the user typed, is returned unchanged);
`canon(text, table)` turns a translated string sent back by a client into the stored Polish one.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar, Token
from datetime import date
from typing import Optional

from .i18n_data import TABLES

LANGS = ("pl", "en")
HEADER, COOKIE = "x-lang", "lang"

_lang: ContextVar[str] = ContextVar("hc_lang", default="pl")
_ALL = {pl: en for table in TABLES.values() for pl, en in table.items()}
_REVERSE = {name: {en.casefold(): pl for pl, en in reversed(list(table.items()))}
            for name, table in TABLES.items()}


def lang() -> str:
    return _lang.get()


def is_en() -> bool:
    return _lang.get() == "en"


def from_request(request) -> str:
    """Header first, then cookie; anything unknown means Polish."""
    for value in (request.headers.get(HEADER), request.cookies.get(COOKIE)):
        value = (value or "").strip().lower()
        if value in LANGS:
            return value
    return "pl"


def set_lang(value: str) -> Token:
    return _lang.set(value if value in LANGS else "pl")


def reset(token: Token) -> None:
    _lang.reset(token)


@contextmanager
def use(value: str):
    token = set_lang(value)
    try:
        yield
    finally:
        reset(token)


def tr(pl: str, en: str) -> str:
    return en if is_en() else pl


def t(text: Optional[str]) -> Optional[str]:
    return _ALL.get(text, text) if is_en() and text else text


def en_of(text: str) -> str:
    """The English form regardless of the current language (for matching logs)."""
    return _ALL.get(text, text)


def canon(text: Optional[str], table: str) -> Optional[str]:
    """The stored (Polish) form of a known English string; anything else is returned as is."""
    if not text:
        return text
    return _REVERSE[table].get(text.strip().casefold(), text)


def dec(text: str) -> str:
    """Format a number written with a decimal point for the current language."""
    return text if is_en() else text.replace(".", ",")


def short_date(day: date, year: bool = False) -> str:
    if is_en():
        return f"{day.day} {day:%b %Y}" if year else f"{day.day} {day:%b}"
    return day.strftime("%d.%m.%Y" if year else "%d.%m")
