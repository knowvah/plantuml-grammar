"""Turn a block's text into the line stream upstream's command loop sees.

Mirrors, at 97a5992:

* ``utils/StartUtils.java:51-63`` (``isStartDirective``) and ``:95-121``
  (``isEndDirective``): a start line is ``\\s*[@\\\\]start`` plus at least one more
  character; the command loop stops at the first line starting with ``[@\\\\]end``
  (``command/PSystemCommandFactory.java:129-132``).
* ``core/DiagramType.java:69-92``: the diagram types come from the text after ``start``.
* ``preproc2/ReadFilterQuoteComment.java:45-80``: ``'`` line comments and ``/' ... '/``
  block comments never reach the factories.
* ``preproc/ReadLineReader.java:89-102``: ``BufferedReader.readLine`` ends a line at
  ``\\n``, ``\\r`` or ``\\r\\n``, a leading U+FEFF is dropped and U+2013 becomes ``-``.
  Nothing else touches the text (tabs and trailing blanks survive), so ``Line.text`` is
  what ``SingleLineCommand2(doTrim=false)`` matches (``SingleLineCommand2.java:76-81,
  :93, :102``); see ``tools.interp.rules``.
* ``StringUtils.java:505-530`` (``trin``): lines are trimmed of every char ``<= ' '``.
* ``EmbeddedDiagram.java:257-300`` and ``:77-78``: ``{{`` / ``{{type`` ... ``}}`` groups
  are glued into one multiline unit (``PSystemCommandFactory.java:288-307``).

* ``BlockUmlBuilder.java:100-135`` (``split_blocks``): a file splits into blocks; a start
  line opens a block (discarding any unterminated one, ``:101-104``), the first end line
  closes it (``:126-135``), and text outside blocks is ignored (``:113``).

Raw source only (``split_block(..., raw=True)``; preprocessed text went through these
already), in upstream's order:

* ``preproc2/ReadFilterMergeLines.java:58-80``: a line that ends in one backslash is
  joined to the next line that is not a comment, except in ditaa blocks. The joined line
  keeps the location of its first line (``text/StringLocated.java:170-175``).
* ``BlockUmlBuilder.java:100-135``: ``@pause`` and ``!exit`` drop lines until ``@unpause``,
  a start line or the end line; ``@append x`` (``utils/StartUtils.java:154-163``) keeps
  ``x``. This runs before comments are removed, so it also acts inside them.
* ``StringLocated.java:208-238`` (``removeInnerComment``): inline ``/' ... '/`` at either
  end of a kept line is removed, and ``/'''word'''/`` anywhere in it.

Known gaps: ``split_blocks`` sees each line before joins, so it ends a block at an end
line that a join would swallow. ``preproc/UncommentReadLine.java:59-82`` removes the text
before a start line or ``@unpause`` (``// @unpause``) from the lines after it; it is not
reproduced.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

LINE_BREAKS = re.compile(r"\r\n|\r|\n")
BYTE_ORDER_MARK = "\ufeff"
EN_DASH, HYPHEN = "\u2013", "-"
TRIN_CHARS = "".join(chr(c) for c in range(ord(" ") + 1))
START_WORD = "start"
END_WORD = "end"
DIRECTIVE_MARKS = ("@", "\\")
LINE_COMMENT = "'"
LONG_COMMENT_START = "/'"
LONG_COMMENT_END = "'/"
EMBEDDED_START = "{{"
EMBEDDED_END = "}}"
EMBEDDED_TYPES = frozenset(
    "board creole chronology chen chart ditaa ebnf files gantt json mindmap nwdiag "
    "packetdiag regex salt uml wbs wire yaml".split()
)
START_KEYWORD_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_")
PAUSE_WORD = "pause"
UNPAUSE_WORD = "unpause"
EXIT_DIRECTIVE = "!exit"
DITAA_KEYWORD = "ditaa"
JOIN_MARK = "\\"
APPEND = re.compile(r"\W*[@\\](?:append|a)\b", re.ASCII | re.IGNORECASE)
MARK_COMMENT = re.compile(r"/'''[-\w]*'''/", re.ASCII)


@dataclass(frozen=True)
class Line:
    """One block line: 1-based number within the block text, raw text, trimmed text."""

    number: int
    text: str
    trimmed: str


@dataclass(frozen=True)
class Block:
    """A block split into its start line, optional keyword, command-loop body, end line."""

    start: Line | None
    keyword: str | None
    body: list[Line]
    end: Line | None = None


def read_line(raw: str) -> str:
    """The text of a line as ``ReadLineReader.readLine`` hands it to the command loop."""
    return raw.removeprefix(BYTE_ORDER_MARK).replace(EN_DASH, HYPHEN)


def trin(text: str) -> str:
    """Upstream ``StringUtils.trin``: strip every leading/trailing char ``<= ' '``."""
    return text.strip(TRIN_CHARS)


def _directive_word(text: str, word: str) -> int | None:
    """Index just past ``[@\\]word`` if ``text`` (after whitespace) starts with it."""
    i = 0
    while i < len(text) and text[i].isspace():
        i += 1
    if i >= len(text) or text[i] not in DIRECTIVE_MARKS:
        return None
    end = i + 1 + len(word)
    return end if text[i + 1 : end] == word else None


def is_start_directive(text: str) -> bool:
    """``StartUtils.isStartDirective`` (``StartUtils.java:51-63``)."""
    end = _directive_word(text, START_WORD)
    return end is not None and end < len(text)


def is_end_directive(text: str) -> bool:
    """``StartUtils.isEndDirective`` (``StartUtils.java:119-121``)."""
    return _directive_word(text, END_WORD) is not None


def start_keyword(text: str) -> str:
    """Lower-cased word after ``@start`` (``uml``, ``mindmap``, ...); ``""`` if none."""
    end = _directive_word(text, START_WORD)
    if end is None:
        return ""
    chars: list[str] = []
    for ch in text[end:].lower():
        if ch not in START_KEYWORD_CHARS:
            break
        chars.append(ch)
    return "".join(chars)


def embedded_type(text: str) -> str | None:
    """``EmbeddedDiagram.getEmbeddedType``: ``{{`` alone is ``uml``, else a known type."""
    stripped = text.strip()
    if not stripped.startswith(EMBEDDED_START):
        return None
    suffix = stripped[len(EMBEDDED_START) :].rstrip()
    if suffix == "":
        return "uml"
    return suffix if suffix in EMBEDDED_TYPES else None


def is_embedded_end(text: str) -> bool:
    """A trimmed line equal to ``}}`` (``PSystemCommandFactory.java:298``)."""
    return text.strip() == EMBEDDED_END


def _line(number: int, text: str) -> Line:
    return Line(number, text, trin(text))


def remove_inner_comment(line: Line) -> Line:
    """``StringLocated.removeInnerComment`` (``StringLocated.java:208-238``)."""
    text = line.text
    if line.trimmed.startswith(LONG_COMMENT_START) and LONG_COMMENT_END in text:
        text = text[text.index(LONG_COMMENT_END) + len(LONG_COMMENT_END) :]
    elif line.trimmed.endswith(LONG_COMMENT_END) and LONG_COMMENT_START in text:
        text = text[: text.rindex(LONG_COMMENT_START)]
    text = MARK_COMMENT.sub("", text)
    return line if text == line.text else _line(line.number, text)


def _next_uncommented(lines: list[Line], i: int) -> tuple[Line | None, int]:
    """The first line from ``i`` on that is not a comment, and the index after it."""
    in_long = False
    while i < len(lines):
        line = lines[i]
        i += 1
        if in_long:
            in_long = not line.trimmed.endswith(LONG_COMMENT_END)
        elif _opens_long_comment(line):
            in_long = True
        elif strip_comments([line]):
            return remove_inner_comment(line), i
    return None, i


def _opens_long_comment(line: Line) -> bool:
    return line.trimmed.startswith(LONG_COMMENT_START) and LONG_COMMENT_END not in line.trimmed


def _ends_with_join_mark(text: str) -> bool:
    """``StringUtils.endsWithBackslash`` (``StringUtils.java:457-459``)."""
    return text.endswith(JOIN_MARK) and not text.endswith(JOIN_MARK * 2)


def merge_lines(lines: list[Line]) -> list[Line]:
    """Join lines that end in a backslash like ``ReadFilterMergeLines`` (:58-80)."""
    merged: list[Line] = []
    joins = True
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if is_start_directive(line.text) and start_keyword(line.text).startswith(DITAA_KEYWORD):
            joins = False
        if is_end_directive(line.text):
            joins = True
        while joins and _ends_with_join_mark(line.text):
            following, i = _next_uncommented(lines, i)
            if following is None:
                break
            line = _line(line.number, line.text[: -len(JOIN_MARK)] + following.text)
        merged.append(line)
    return merged


def _appended(line: Line) -> list[Line]:
    """``StartUtils.getPossibleAppend``: what ``@append`` keeps of a paused line, if any."""
    found = APPEND.match(line.text)
    return [_line(line.number, trin(line.text[found.end() :]))] if found else []


def drop_paused(lines: list[Line]) -> list[Line]:
    """The lines ``BlockUmlBuilder`` (:100-135) keeps, up to the first end line."""
    kept: list[Line] = []
    paused = False
    for line in lines:
        if is_start_directive(line.text):
            paused = False
        if (
            _directive_word(line.text, PAUSE_WORD) is not None
            or line.text.strip() == EXIT_DIRECTIVE
        ):
            paused = True
        if is_end_directive(line.text):
            return [*kept, line]
        kept.extend(_appended(line) if paused else [line])
        if _directive_word(line.text, UNPAUSE_WORD) is not None:
            paused = False
    return kept


def strip_comments(lines: list[Line]) -> list[Line]:
    """Drop comment lines exactly like ``ReadFilterQuoteComment.readLine`` (:52-77)."""
    kept: list[Line] = []
    in_long = False
    for line in lines:
        trim = line.text.replace("\t", " ").strip()
        if in_long:
            in_long = not trim.endswith(LONG_COMMENT_END)
        elif trim.startswith(LINE_COMMENT):
            continue
        elif trim.startswith(LONG_COMMENT_START):
            if trim.endswith(LONG_COMMENT_END):
                continue
            if LONG_COMMENT_END not in trim:
                in_long = True
                continue
            kept.append(line)
        else:
            kept.append(line)
    return kept


def split_block(block_text: str, raw: bool = False) -> Block:
    """Split into start line, keyword and the lines the command loop iterates.

    A block without a leading ``@start`` line is treated as body only (the harness may
    hand over bare bodies); ``keyword`` is then ``None``. ``raw``: the text has not been
    preprocessed, so lines are joined and paused lines and inner comments are dropped.
    """
    texts = [read_line(t) for t in LINE_BREAKS.split(block_text)]
    lines = [_line(n, t) for n, t in enumerate(texts, start=1)]
    if raw:
        lines = drop_paused(merge_lines(lines))
    first = next((i for i, ln in enumerate(lines) if ln.trimmed), None)
    start: Line | None = None
    keyword: str | None = None
    rest = lines
    if first is not None and is_start_directive(lines[first].text):
        start = lines[first]
        keyword = start_keyword(start.text)
        rest = lines[first + 1 :]
    body: list[Line] = []
    for line in strip_comments(rest):
        if is_end_directive(line.text):
            return Block(start, keyword, body, line)
        body.append(remove_inner_comment(line) if raw else line)
    return Block(start, keyword, body)


def split_blocks(text: str) -> list[str]:
    """The ``@start...@end`` blocks of a file, as ``BlockUmlBuilder`` finds them."""
    blocks: list[str] = []
    current: list[str] | None = None
    for raw in text.split("\n"):
        line = raw.rstrip("\r")
        if is_start_directive(line):
            current = []
        if current is None:
            continue
        current.append(line)
        if is_end_directive(line):
            blocks.append("\n".join(current))
            current = None
    return blocks
