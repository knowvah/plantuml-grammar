"""``tools.interp.directives``: JSON values and rejections the preprocessor may explain."""

import pytest

from tools.interp.directives import Preprocessed, json_value_end, may_explain
from tools.interp.source import Line, trin


def lines(*texts: str) -> list[Line]:
    return [Line(n, t, trin(t)) for n, t in enumerate(texts, start=1)]


@pytest.mark.parametrize(
    ("body", "end"),
    [
        (["!$x = {", '"a": [', "{},", "{}", "]}", "A"], 5),
        (['!$x = {"a": [', "1]", "}", "A"], 3),
        (["!global $x ?= [", "[1],", "2]"], 3),
        (['!$x = {"a": "}\\"}"', "}"], 2),
        (["!x={}", "A"], 1),
        (["!$x = {", '"a": 1'], None),
        (["!$x = 1 + {", "}"], None),
        (["!$x =", "{}"], None),
        (["!if {", "}"], None),
    ],
)
def test_json_value_end(body: list[str], end: int | None) -> None:
    assert json_value_end(lines(*body), 0) == end


def explained(directives: list[str], text: str, branch: bool = False) -> bool:
    """Is a failure at ``text``, right after ``directives``, one the preprocessor may explain?"""
    failing = Line(len(directives) + 1, text, trin(text))
    pre = Preprocessed([failing], lines(*directives), {failing.number} if branch else set())
    return may_explain(pre, failing.number)


@pytest.mark.parametrize(
    ("directive", "text"),
    [
        ("!procedure $p($a)", "$p(X)"),
        ("!procedure $p($a)", "x$p(X)"),
        ("!unquoted final function f($a)", "A f(X)"),
        ("!define mod(x) class x", "mod(A)"),
        ("!definelong LONG", "LONG()"),
        ("!define WORD class", "WORD A"),
        ("!define WORD class", "a\\nWORD A"),
        ("!$v = 1", "a$v b"),
        ("  !global $v ?= 1", "$v"),
        ("!foreach $i in [1]", "$i"),
        ("!include x.puml", "Person(a)"),
        ("!includesub x!Y", "$tag"),
        ("!import x", "Person(a)"),
        ("!theme plain", "$success(a)"),
        ("!$v = %set_variable_value('$w', 1)", "$w"),
        ("!log x", "%chr(65)"),
    ],
)
def test_a_line_that_uses_an_expandable_name_is_explained(directive: str, text: str) -> None:
    assert explained([directive], text) is True


@pytest.mark.parametrize(
    ("directive", "text"),
    [
        ("!procedure $p($a)", "]]] bad"),
        ("!procedure $p($a)", "$p"),
        ("!procedure $p($a)", "$pq(X)"),
        ("!define mod(x) class x", "xmod(A)"),
        ("!define WORD class", "WORDS A"),
        ("!define WORD class", "AWORD"),
        ("!define WORD class", "\U0001f600WORD"),
        ("!$v = 1", "$vw"),
        ("!include x.puml", "]]] bad"),
        ("!log x", "Person(a)"),
    ],
)
def test_other_lines_are_not_explained(directive: str, text: str) -> None:
    assert explained([directive], text) is False


def test_a_line_in_a_branch_is_explained() -> None:
    assert explained(["!if 1"], "]]] bad", branch=True) is True


def test_a_name_declared_later_does_not_explain() -> None:
    body = [Line(1, "$p()", "$p()")]
    assert may_explain(Preprocessed(body, [Line(2, "!procedure $p()", "")], set()), 1) is False


def test_a_failure_of_the_whole_block_is_explained_by_any_line() -> None:
    call, plain = lines("%chr(65)", "A")
    include = Line(3, "!include x", "!include x")
    end = 9
    assert may_explain(Preprocessed([call, plain], [], set()), end) is True
    assert may_explain(Preprocessed([plain], [], set()), end) is False
    assert may_explain(Preprocessed([plain], [], {plain.number}), end) is True
    assert may_explain(Preprocessed([], [include], set()), end) is True
    assert may_explain(Preprocessed([], [Line(3, "!$x = 1", "")], set()), end) is False


@pytest.mark.parametrize(
    ("body", "number", "expected"),
    [
        (["<style>", "a {", "x", "$p()", "}", "</style>"], 3, True),
        (["<style>", "$p()", "</style>", "x"], 4, False),
        (["<style>", "x", "</style>", "$p()"], 2, False),
        (["$p()", "<style>", "x"], 3, False),
        (["<style>", "x", "$p()"], 2, True),
    ],
)
def test_a_style_block_is_explained_as_a_whole(
    body: list[str], number: int, expected: bool
) -> None:
    pre = Preprocessed(lines(*body), [Line(0, "!procedure $p()", "")], set())
    assert may_explain(pre, number) is expected
