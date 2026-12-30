## Observation: upstream rewrites raw source in a fixed order before preprocessing
- **Context**: Issue #20, valid blocks rejected in raw mode.
- **Finding**: Joined lines come first (`ReadFilterMergeLines`), then `@pause` / `!exit`
  (`BlockUmlBuilder`), then comments (`TContext.buildCodeIterator`). So a pause acts
  inside a long comment and can hide its end, and a line comment that ends in a
  backslash swallows the next line. `/' x '/` in the middle of a line is not removed.
- **Impact**: Changing the order changes verdicts; `tests/fixtures/preproc/source` pins it.
- **Confidence**: High (oracle verdicts at 97a5992)

## Observation: the oracle jar moved with the plantuml-ts rename
- **Context**: Running the oracle for #20.
- **Finding**: `tools/config.py` defaults point at `../plantuml-ts`, now
  `../plantuml-engine`; the pinned jar is under its `oracle/dist/stock/`.
- **Impact**: Set `PLANTUML_JAR` (and `CORPUS_PLANTUML_TS`) or the oracle and corpus
  tests cannot run.
- **Confidence**: High
