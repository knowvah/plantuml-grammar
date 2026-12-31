# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/). Public contracts: the model schema
`schema_version`, the `dist/` TextMate scope names, the engine JSON format
`engine_format`, and the TypeScript engine API (`loadEngine`, `Interpreter`, `accepts`
and the `Verdict` type).

## [Unreleased]

### Added
- Verdict status `uncertain` (#21). With `raw: true` the engine does not expand the
  preprocessor, so it rejects valid blocks that rely on it. Such a rejection now has status
  `uncertain` instead of `reject` when the failing line is in a `!if`, `!while` or
  `!foreach` body, or uses a name the preprocessor may replace: a declared procedure,
  function, macro or variable, a `%function(`, or any `name(` or `$name` after an include
  or theme. `accepted` is still `false`, and `firstFailure` is unchanged.

### Fixed
- With `raw: true`, `accepts` no longer rejects valid blocks whose source upstream rewrites
  before it preprocesses them (#20): a line that ends in a backslash is joined to the next
  one, lines after `@pause` or `!exit` are dropped until `@unpause` (`@append` lines are
  kept), and `/' ... '/` comments at the start or end of a line are removed. A failure in
  a joined line names its first line, as the jar does.
- With `raw: true`, a JSON value assigned over several lines is read to its end when it
  holds nested arrays or objects, instead of rejecting the block at one of its lines.

### Changed
- The engine's stated runtime floor is current browsers and JetBrains IDEs from 2026.2
  (Chromium 144) instead of "JCEF 122", and the test that confined the engine JSON to
  ES2018 regex syntax is retired. The emitted regexes are unchanged (flag `u`, ASCII case
  folding spelled out as `[aA]`): rewriting those letters to `(?i:…)` groups was measured
  to leave the first verdict unchanged (TIMING 233 to 225 ms, HELP 218 to 221 ms, within
  run-to-run noise) while saving 8 KB of gzip, so the engine does not use them.

## [1.0.2] - 2026-10-27

### Fixed
- The `@startregex` well-formed line (`RX_WELL_FORMED`) is parsed natively in the engine
  (`packages/engine/src/native-regex.ts`), like the two recursive JSON leaves, instead of
  by a 465 KB regex unrolled to eight levels of nesting. The median first verdict for the
  REGEX family drops from 1,070 ms to 11 ms, the engine JSON from 4.4 MB to 3.8 MB
  (118 KB gzip), and nesting depth is no longer bounded, which removes a divergence from
  the Python interpreter. The parser agrees with the Python `regex` match of the leaf on
  4,000 generated lines, the generator pieces and their pairs, 90 hand-written edge
  cases and every regex line of the fixtures and corpora (0 disagreements); conformance
  goldens and corpus parity are unchanged.

## [1.0.1] - 2026-10-26

### Fixed
- The engine's first verdict in a fresh process is faster: V8 compiles a regex on first
  use, and the 8 KB-and-larger patterns that dominated that cost now sit behind guards,
  small regexes that every line the pattern matches also matches
  (`tools/emit/guard.py`). A pattern is built and compiled only once a line passes its
  guard. Median first verdict, before and after: GANTT 469 to 68 ms, CLASS 328 to 103 ms,
  ACTIVITY 293 to 123 ms, STATE 247 to 142 ms, TIMING 464 to 235 ms, CHEN_EER 67 to 29 ms.
  Verdicts are unchanged (conformance goldens; engine equality 0 on all three corpora).
  The engine JSON gains an optional `guard` on patterns, still `engine_format` 1: an
  older engine ignores it.

### Added
- `npm run bench -w packages/engine`: load, first and second verdict per diagram family
  in fresh processes, with `--patterns` for the costliest regexes.

## [1.0.0] - 2026-10-26

### Added
- The PlantUML command model (`model/`, `schema_version` 1): models generated from the
  upstream sources at `97a5992` (`1.2026.8beta1`) by the Java extractor and the translator,
  refined by hand per diagram family, each rule citing its upstream `file:line`.
- The interpreter (`tools/interp`): ordered first-match command matching over a context
  stack, with Java regex semantics (`tools/model/java_regex.py`), as PlantUML runs its
  command factories.
- The TextMate grammar `dist/plantuml.tmLanguage.json` (`source.plantuml`), generated from
  the model and proved with `vscode-textmate`.
- The parity harness (`tools/validate`): every `@start...@end` block of the vega,
  plantuml-ts and pdiff corpora through the PlantUML jar and the interpreter, with every
  false accept or reject classified (`reports/classify/`).
- The TypeScript engine (`packages/engine`): a port of the interpreter with a browser-safe
  core (ES2022, no Node APIs) and the public API `loadEngine`, `Interpreter` and
  `accepts`. Its verdicts equal the Python interpreter's in `accepted`, `diagram`,
  `model`, `status` and `first_failure` on all 3,672 conformance goldens
  (`tests/conformance`, recorded by `tools.validate.conformance`) and on every block of
  the three corpora (0 mismatches).
- `dist/plantuml.engine.json` (`engine_format` 1): the resolved model with every regex
  translated to ES2018 JavaScript (flag `u`), prefix-closure regexes for multi-line joins,
  and native recognizers for the two recursive JSON leaves; generated by
  `tools.emit.build`.
- A JSONL CLI for the engine with a killable worker pool
  (`node packages/engine/dist/cli.js --engine <path>`), and `--engine py|ts|both` in the
  parity harness, with TS reports (`reports/parity-*-ts.*`) and a Python/TS equality
  report (`reports/engine-equality-*`).
- The npm package `@knowvah/plantuml-grammar` (the `packages/engine` workspace): the
  TextMate grammar, the engine model and the engine's browser-safe core, published by
  semantic-release with npm trusted publishing and mirrored to GitHub Packages
  ([PUBLISHING.md](PUBLISHING.md)).

### Changed
- The nwdiag packet field regexes (`PK_ZERO_FIELD`, `PK_NONZERO_FIELD`) are rewritten
  without regex conditionals, which JavaScript lacks, as an exact enumeration over the
  bounded field digits. Interpreter verdicts and parity are unchanged.

[Unreleased]: https://github.com/knowvah/plantuml-grammar/compare/v1.0.2...HEAD
[1.0.2]: https://github.com/knowvah/plantuml-grammar/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/knowvah/plantuml-grammar/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/knowvah/plantuml-grammar/releases/tag/v1.0.0
