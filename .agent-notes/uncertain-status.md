## Observation: judging only the reported failure is enough for `uncertain`
- **Context**: Issue #21; rules scored against the jar on 32,294 raw blocks (corpora of
  plantuml-engine, pdiff and upstream, deduplicated by file).
- **Finding**: Looking only at the line of the furthest failure covers all 618 valid
  blocks that raw mode rejected, once nested JSON values and `<style>` blocks are handled
  (48 accepted, 570 uncertain). 201 of 267 invalid blocks stay a certain `reject`.
  Treating every line after an expansion or include as uncertain added almost nothing.
- **Impact**: Start from this rule if a new case turns up; widen it per construct.
- **Confidence**: High (oracle verdicts at 97a5992)

## Observation: a failure inside `<style>` can name an innocent line
- **Context**: `assets/stdlib/edgy/edgy.puml` in plantuml-engine.
- **Finding**: A line the style block cannot take (a procedure call) fails the block, and
  the reported line is an earlier line of the block, not the call.
- **Impact**: `firstFailure` inside a style block is approximate in raw mode.
- **Confidence**: High
