# How Mend and Anvil fit together

| Repository | Owns |
| --- | --- |
| [Mend](https://github.com/medevilunknown/Mend) | Specification, RFCs, examples, editor support, benchmarks, experiments, website |
| [Anvil](https://github.com/medevilunknown/ANVIL) | Compiler, diagnostics, conformance corpus, compiler benchmarks |

This repository contains a copy of Anvil at one commit, so Mend works offline from a single clone. The commit is linked in the [README](../README.md). The copy covers `compiler/*.py`, `tests/test_anvil.py` and `examples/*.mend`. Never edit those files here.

To change the language:

1. Write an RFC here if the change needs one.
2. Change Anvil, with corpus programs, and merge it.
3. Copy the published revision here and update the pin.
4. Update [SPEC.md](SPEC.md), the [editor grammar](../editors/vscode) and the examples in the same pull request.

The [Anvil architecture](https://github.com/medevilunknown/ANVIL/blob/main/docs/architecture.md) describes the compiler's stages and JSON interfaces.

## Website

`site/build.py` writes static pages into `blog/`, which Vercel serves without a build step. Generated pages are committed. Run it after changing `site/`, `docs/` or an example. A test fails if the output is out of date. Articles and data in `blog/` are written by hand. See [JOURNAL.md](JOURNAL.md).
