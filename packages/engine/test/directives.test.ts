// Ports tests/interp/test_directives.py.
import { describe, expect, it } from "vitest";
import { jsonValueEnd, mayExplain } from "../src/directives.js";
import { trin, type Line } from "../src/source.js";

const line = (number: number, text: string): Line => ({ number, text, trimmed: trin(text) });
const lines = (...texts: string[]): Line[] => texts.map((text, i) => line(i + 1, text));

describe("jsonValueEnd", () => {
  it.each([
    { body: ["!$x = {", '"a": [', "{},", "{}", "]}", "A"], end: 5 },
    { body: ['!$x = {"a": [', "1]", "}", "A"], end: 3 },
    { body: ["!global $x ?= [", "[1],", "2]"], end: 3 },
    { body: ['!$x = {"a": "}\\"}"', "}"], end: 2 },
    { body: ["!x={}", "A"], end: 1 },
    { body: ["!$x = {", '"a": 1'], end: null },
    { body: ["!$x = 1 + {", "}"], end: null },
    { body: ["!$x =", "{}"], end: null },
    { body: ["!if {", "}"], end: null },
    { body: [], end: null },
  ])("$body ends at $end", ({ body, end }) => {
    expect(jsonValueEnd(lines(...body), 0)).toBe(end);
  });
});

describe("mayExplain", () => {
  const explained = (directive: string, text: string): boolean =>
    mayExplain({ body: [line(2, text)], directives: [line(1, directive)], branch: new Set() }, 2);

  it.each([
    ["!procedure $p($a)", "$p(X)"],
    ["!procedure $p($a)", "x$p(X)"],
    ["!unquoted final function f($a)", "A f(X)"],
    ["!define mod(x) class x", "mod(A)"],
    ["!definelong LONG", "LONG()"],
    ["!define WORD class", "WORD A"],
    ["!define WORD class", "a\\nWORD A"],
    ["!$v = 1", "a$v b"],
    ["  !global $v ?= 1", "$v"],
    ["!foreach $i in [1]", "$i"],
    ["!include x.puml", "Person(a)"],
    ["!includesub x!Y", "$tag"],
    ["!import x", "Person(a)"],
    ["!theme plain", "$success(a)"],
    ["!$v = %set_variable_value('$w', 1)", "$w"],
    ["!log x", "%chr(65)"],
  ])("explains %j then %j", (directive, text) => {
    expect(explained(directive, text)).toBe(true);
  });

  it.each([
    ["!procedure $p($a)", "]]] bad"],
    ["!procedure $p($a)", "$p"],
    ["!procedure $p($a)", "$pq(X)"],
    ["!define mod(x) class x", "xmod(A)"],
    ["!define WORD class", "WORDS A"],
    ["!define WORD class", "AWORD"],
    ["!define WORD class", "\u{1F600}WORD"],
    ["!$v = 1", "$vw"],
    ["!include x.puml", "]]] bad"],
    ["!log x", "Person(a)"],
  ])("does not explain %j then %j", (directive, text) => {
    expect(explained(directive, text)).toBe(false);
  });

  it("explains a line in a branch", () => {
    const pre = { body: [line(2, "]]] bad")], directives: [line(1, "!if 1")], branch: new Set([2]) };
    expect(mayExplain(pre, 2)).toBe(true);
  });

  it("ignores a name declared later", () => {
    const pre = { body: [line(1, "$p()")], directives: [line(2, "!procedure $p()")], branch: new Set<number>() };
    expect(mayExplain(pre, 1)).toBe(false);
  });

  it("explains a failure of the whole block by any line", () => {
    const none = new Set<number>();
    expect(mayExplain({ body: lines("%chr(65)", "A"), directives: [], branch: none }, 9)).toBe(true);
    expect(mayExplain({ body: lines("A"), directives: [], branch: none }, 9)).toBe(false);
    expect(mayExplain({ body: lines("A"), directives: [], branch: new Set([1]) }, 9)).toBe(true);
    expect(mayExplain({ body: [], directives: lines("!include x"), branch: none }, 9)).toBe(true);
    expect(mayExplain({ body: [], directives: lines("!$x = 1"), branch: none }, 9)).toBe(false);
  });

  it.each([
    { body: ["<style>", "a {", "x", "$p()", "}", "</style>"], number: 3, expected: true },
    { body: ["<style>", "$p()", "</style>", "x"], number: 4, expected: false },
    { body: ["<style>", "x", "</style>", "$p()"], number: 2, expected: false },
    { body: ["$p()", "<style>", "x"], number: 3, expected: false },
    { body: ["<style>", "x", "$p()"], number: 2, expected: true },
  ])("explains a style block as a whole: $body at $number", ({ body, number, expected }) => {
    const pre = { body: lines(...body), directives: [line(0, "!procedure $p()")], branch: new Set<number>() };
    expect(mayExplain(pre, number)).toBe(expected);
  });
});
