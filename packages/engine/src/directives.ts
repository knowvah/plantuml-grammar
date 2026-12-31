// Port of tools/interp/directives.py: what the preprocessor directives of a raw block say
// about its other lines.
//
// The preproc model consumes directives; it does not expand anything. This module answers
// two questions about the text it consumed:
//
// * `jsonValueEnd`: where a JSON value assigned over several lines ends. Upstream appends
//   the next line until the value parses (tim/iterator/CodeIteratorAffectation.java:77-92).
// * `mayExplain`: could upstream have seen something else than the line that failed? It
//   could if the line is in a branch or loop (`!if`, `!while`, `!foreach`), or if it uses a
//   name the preprocessor replaces. Where a name counts as used follows
//   TContext.getFunctionNameAt (tim/TContext.java:909-920) and
//   VariableManager.getVarnameAt (tim/VariableManager.java:148-169).
//
// Included files and themes are not read, so after one any `name(` or `$name` counts. A
// declaration is not evaluated either: one in a branch, or `!undef` after it, still counts.
import type { Line } from "./source.js";

const LETTER = "\\p{L}_\\u{10000}-\\u{10FFFF}";
const IDENT = `[${LETTER}][${LETTER}0-9]*`;
const DECLARATION = new RegExp(
  `^\\s*!\\s*(?:(?<word>define)|definelong|(?:(?:unquoted|final)\\s+)*(?:function|procedure))` +
    `\\s+(?<name>\\$?${IDENT})(?<paren>\\()?`,
  "u",
);
const ASSIGNMENT = new RegExp(`^\\s*!\\s*(?:(?:local|global)\\s+)?(?<name>\\$?${IDENT})\\s*\\??=\\s*`, "u");
const LOOP_VARIABLE = new RegExp(`^\\s*!foreach\\s*(?<name>\\$?${IDENT})`, "u");
/** Brings in names that are not in the text. */
const OPENS_SCOPE = /^\s*!(?:include|import|theme)|%set_variable_value\(/;
const BUILTIN_CALL = /%[a-z_0-9]+\(/;
const ANY_NAME = new RegExp(`\\$${IDENT}|${IDENT}\\(`, "u");
/** One UTF-16 unit; a surrogate is half of an astral character, which counts as a letter. */
const WORD_UNIT = /^[\p{L}_0-9\ud800-\udfff]/u;
const STYLE_OPEN = /^<style.*>$/i;
const STYLE_CLOSE = /^<\/style>$/i;
const CALL_OPEN = "(";
const VARIABLE_MARK = "$";
const NEWLINE_ESCAPE = "\\n";
const QUOTE = '"';
const ESCAPE = "\\";
const JSON_OPEN = "{[";
const JSON_CLOSE = "}]";

/**
 * A raw body after the preproc model: diagram lines, directive lines, and the numbers of
 * the diagram lines inside a branch or loop.
 */
export interface Preprocessed {
  readonly body: Line[];
  readonly directives: Line[];
  readonly branch: ReadonlySet<number>;
}

/** A name the preprocessor replaces; `token` ends in `(` for a call. */
interface Declared {
  readonly token: string;
  readonly line: number;
}

interface JsonState {
  depth: number;
  inString: boolean;
}

/** Index after the JSON value that line `i` assigns; `null`: none, or not closed. */
export function jsonValueEnd(lines: readonly Line[], i: number): number | null {
  const first = lines[i]?.text ?? "";
  const found = ASSIGNMENT.exec(first);
  if (found === null) return null;
  const value = first.slice(found[0].length);
  if (value === "" || !JSON_OPEN.includes(value.charAt(0))) return null;
  const state: JsonState = { depth: 0, inString: false };
  scanJson(value, state);
  let next = i + 1;
  while (state.depth > 0) {
    const line = lines[next];
    if (line === undefined) return null;
    scanJson(line.text, state);
    next += 1;
  }
  return next;
}

/** Update the bracket depth and string state with `text`. */
function scanJson(text: string, state: JsonState): void {
  let escaped = false;
  for (const ch of text) {
    if (state.inString) {
      state.inString = escaped || ch !== QUOTE;
      escaped = ch === ESCAPE && !escaped;
    } else if (ch === QUOTE) {
      state.inString = true;
    } else if (JSON_OPEN.includes(ch)) {
      state.depth += 1;
    } else if (JSON_CLOSE.includes(ch)) {
      state.depth -= 1;
    }
  }
}

function declared(line: Line): Declared | null {
  const { word, name, paren } = DECLARATION.exec(line.text)?.groups ?? {};
  if (name !== undefined) {
    const call = word === undefined || paren !== undefined;
    return { token: call ? name + CALL_OPEN : name, line: line.number };
  }
  const assigned = (ASSIGNMENT.exec(line.text) ?? LOOP_VARIABLE.exec(line.text))?.groups?.name;
  return assigned === undefined ? null : { token: assigned, line: line.number };
}

function uses(text: string, token: string): boolean {
  for (let at = text.indexOf(token); at !== -1; at = text.indexOf(token, at + 1)) {
    const glued =
      !token.startsWith(VARIABLE_MARK) &&
      at > 0 &&
      WORD_UNIT.test(text.charAt(at - 1)) &&
      text.slice(Math.max(0, at - 2), at) !== NEWLINE_ESCAPE;
    const ends = token.endsWith(CALL_OPEN) || !WORD_UNIT.test(text.charAt(at + token.length));
    if (!glued && ends) return true;
  }
  return false;
}

/** Index of the last line that matches `pattern`, or -1. */
const lastMatch = (lines: readonly Line[], pattern: RegExp): number =>
  lines.reduce((last, ln, i) => (pattern.test(ln.trimmed) ? i : last), -1);

/**
 * The diagram line `number`, with the rest of its `<style>` block if it is in one. A style
 * block is one command: a line that breaks it can fail it at an earlier line.
 */
function failingUnit(body: readonly Line[], number: number): readonly Line[] {
  const at = body.findIndex((ln) => ln.number === number);
  if (at === -1) return [];
  const first = lastMatch(body.slice(0, at + 1), STYLE_OPEN);
  const closed = lastMatch(body.slice(0, at), STYLE_CLOSE);
  if (first === -1 || closed > first) return body.slice(at, at + 1);
  const close = body.findIndex((ln, i) => i >= at && STYLE_CLOSE.test(ln.trimmed));
  return body.slice(first, close === -1 ? body.length : close + 1);
}

/**
 * May the preprocessor explain a failure at line `number`?
 *
 * A number that is no diagram line (the start or end line) is a failure of the whole
 * block; any line that may expand, or an include, explains it.
 */
export function mayExplain(pre: Preprocessed, number: number): boolean {
  const names = pre.directives.map(declared).filter((n): n is Declared => n !== null);
  const opened = [...pre.directives, ...pre.body].filter((ln) => OPENS_SCOPE.test(ln.text));
  const expands = (line: Line): boolean =>
    pre.branch.has(line.number) ||
    BUILTIN_CALL.test(line.text) ||
    (opened.some((ln) => ln.number < line.number) && ANY_NAME.test(line.text)) ||
    names.some((n) => n.line < line.number && uses(line.text, n.token));
  const failing = failingUnit(pre.body, number);
  return failing.length === 0 ? opened.length > 0 || pre.body.some(expands) : failing.some(expands);
}
