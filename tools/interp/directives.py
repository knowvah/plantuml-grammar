"""What the preprocessor directives of a raw block say about its other lines.

The preproc model consumes directives; it does not expand anything. This module answers
two questions about the text it consumed:

* ``json_value_end``: where a JSON value assigned over several lines ends. Upstream appends
  the next line until the value parses (``tim/iterator/CodeIteratorAffectation.java:77-92``).
* ``may_explain``: could upstream have seen something else than the line that failed? It
  could if the line is in a branch or loop (``!if``, ``!while``, ``!foreach``), or if it
  uses a name the preprocessor replaces. Where a name counts as used follows
  ``TContext.getFunctionNameAt`` (``tim/TContext.java:909-920``) and
  ``VariableManager.getVarnameAt`` (``tim/VariableManager.java:148-169``).

Included files and themes are not read, so after one any ``name(`` or ``$name`` counts. A
declaration is not evaluated either: one in a branch, or ``!undef`` after it, still counts.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

import regex

from tools.interp.source import Line

LETTER = r"\p{L}_\U00010000-\U0010FFFF"
IDENT = rf"[{LETTER}][{LETTER}0-9]*"
DECLARATION = regex.compile(
    rf"\s*!\s*(?:(?P<word>define)|definelong|(?:(?:unquoted|final)\s+)*(?:function|procedure))"
    rf"\s+(?P<name>\$?{IDENT})(?P<paren>\()?"
)
ASSIGNMENT = regex.compile(rf"\s*!\s*(?:(?:local|global)\s+)?(?P<name>\$?{IDENT})\s*\??=\s*")
LOOP_VARIABLE = regex.compile(rf"\s*!foreach\s*(?P<name>\$?{IDENT})")
# Brings in names that are not in the text.
OPENS_SCOPE = regex.compile(r"\s*!(?:include|import|theme)|.*%set_variable_value\(")
BUILTIN_CALL = regex.compile(r"%[a-z_0-9]+\(")
ANY_NAME = regex.compile(rf"\${IDENT}|{IDENT}\(")
WORD_CHAR = regex.compile(rf"[{LETTER}0-9]")
STYLE_OPEN = regex.compile(r"<style.*>", regex.IGNORECASE)
STYLE_CLOSE = regex.compile(r"</style>", regex.IGNORECASE)
CALL_OPEN = "("
VARIABLE_MARK = "$"
NEWLINE_ESCAPE = "\\n"
QUOTE, ESCAPE = '"', "\\"
JSON_OPEN, JSON_CLOSE = "{[", "}]"


@dataclass(frozen=True)
class Preprocessed:
    """A raw body after the preproc model: diagram lines, directive lines, and the numbers
    of the diagram lines inside a branch or loop."""

    body: list[Line]
    directives: list[Line]
    branch: AbstractSet[int]


@dataclass(frozen=True)
class _Declared:
    """A name the preprocessor replaces; ``token`` ends in ``(`` for a call."""

    token: str
    line: int


def json_value_end(lines: Sequence[Line], i: int) -> int | None:
    """Index after the JSON value that line ``i`` assigns; ``None`` = none, or not closed."""
    found = ASSIGNMENT.match(lines[i].text)
    if found is None or lines[i].text[found.end() : found.end() + 1] not in tuple(JSON_OPEN):
        return None
    depth, text = 0, lines[i].text[found.end() :]
    in_string = False
    for j in range(i, len(lines)):
        depth, in_string = _json_depth(text if j == i else lines[j].text, depth, in_string)
        if depth <= 0:
            return j + 1
    return None


def _json_depth(text: str, depth: int, in_string: bool) -> tuple[int, bool]:
    """Bracket depth and string state after ``text``."""
    escaped = False
    for ch in text:
        if in_string:
            in_string = escaped or ch != QUOTE
            escaped = ch == ESCAPE and not escaped
        elif ch == QUOTE:
            in_string = True
        else:
            depth += (ch in JSON_OPEN) - (ch in JSON_CLOSE)
    return depth, in_string


def _declared(directives: Iterable[Line]) -> list[_Declared]:
    names: list[_Declared] = []
    for line in directives:
        found = DECLARATION.match(line.text)
        if found is not None:
            call = found["word"] is None or found["paren"] is not None
            names.append(_Declared(found["name"] + (CALL_OPEN if call else ""), line.number))
            continue
        found = ASSIGNMENT.match(line.text) or LOOP_VARIABLE.match(line.text)
        if found is not None:
            names.append(_Declared(found["name"], line.number))
    return names


def _uses(text: str, token: str) -> bool:
    at = text.find(token)
    while at != -1:
        glued = (
            token[0] != VARIABLE_MARK
            and WORD_CHAR.match(text[at - 1 : at]) is not None
            and text[max(0, at - 2) : at] != NEWLINE_ESCAPE
        )
        rest = text[at + len(token) :]
        if not glued and (token.endswith(CALL_OPEN) or WORD_CHAR.match(rest) is None):
            return True
        at = text.find(token, at + 1)
    return False


def _failing_unit(body: list[Line], number: int) -> list[Line]:
    """The diagram line ``number``, with the rest of its ``<style>`` block if it is in one.

    A style block is one command: a line that breaks it can fail it at an earlier line.
    """
    at = next((i for i, ln in enumerate(body) if ln.number == number), None)
    if at is None:
        return []
    first = at
    while first > 0 and not STYLE_OPEN.fullmatch(body[first].trimmed):
        first -= 1
        if STYLE_CLOSE.fullmatch(body[first].trimmed):
            return [body[at]]
    if not STYLE_OPEN.fullmatch(body[first].trimmed):
        return [body[at]]
    closes = (i for i in range(at, len(body)) if STYLE_CLOSE.fullmatch(body[i].trimmed))
    return body[first : next(closes, len(body) - 1) + 1]


def may_explain(pre: Preprocessed, number: int) -> bool:
    """May the preprocessor explain a failure at line ``number``?

    A number that is no diagram line (the start or end line) is a failure of the whole
    block; any line that may expand, or an include, explains it.
    """
    names = _declared(pre.directives)
    opened = [ln.number for ln in (*pre.directives, *pre.body) if OPENS_SCOPE.match(ln.text)]

    def expands(line: Line) -> bool:
        return (
            line.number in pre.branch
            or BUILTIN_CALL.search(line.text) is not None
            or (any(n < line.number for n in opened) and ANY_NAME.search(line.text) is not None)
            or any(n.line < line.number and _uses(line.text, n.token) for n in names)
        )

    failing = _failing_unit(pre.body, number)
    return any(map(expands, failing or pre.body)) or (not failing and bool(opened))
