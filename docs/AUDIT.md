# Audit of Mend, Anvil and Revim

28 December 2026. What exists, what does not, and what a new reader can do today. [capabilities.json](capabilities.json) has the same facts for programs and is kept current: each capability with its state, evidence, limits and next action. A test fails when a claim there has no evidence file.

This page is a record of one day. [STATUS](STATUS.md) and [ROADMAP](ROADMAP.md) stay current.

## In short

- **The compiler is real and small.** Numbers, text constants, arrays, structures, functions and loops work. Two compilers, in Python and Rust, produce the same C.
- **Contracts are what sets Mend apart.** `@deny` rejects a function that can print, use checked arithmetic, recurse or copy, through any number of calls.
- **Nobody can use it for real work yet.** There is no heap, no modules, no library. C functions can be called, with numbers only.
- **Revim now reads compiler data.** Before this audit it did not know Mend at all.
- **There is no release and no known public address** for the current website.

## What an unfamiliar developer can do

The steps come from the project's first milestone. "Yes" means that it was tried and works from the repository. As long as the site is not deployed, trying it takes a local copy.

| Step | Today |
| --- | --- |
| 1. Visit the deployed website | **No.** It has to be imported in Vercel by the maintainer |
| 2–3. Understand what Mend and Anvil do | Yes, in the site and both READMEs |
| 4. Understand what Revim does | Partly. The playground explains the map, but there is no page about Revim |
| 5. Understand the licence | Yes. Both READMEs offer the [MIT License](../LICENSE-MIT) or [Apache 2.0](../LICENSE) with an [exception](../EXCEPTION.txt) for compiled programs |
| 6–9. Open the playground, edit, run, read errors | Yes |
| 10–12. Look at the syntax tree, IR and C | Yes, as text |
| 13–14. Open the map and follow calls | Yes |
| 15–17. Break a contract, see the function and the line | Yes |
| 18–19. Fix it and watch the map change | Yes, with a summary of what changed |
| 20. See real benchmark results | Yes, with every raw run |
| 21–23. Try a simulated solid-state drive | **No.** Nothing exists |
| 24. Read the documentation | Yes |
| 25–26. Read the book and papers | **No.** The manuscripts are not in the repositories |
| 27–28. Install it and reproduce an example | Yes. A test runs the guide's commands |
| 29–30. See the roadmap, and what is unfinished | Yes |
| 31. Find out how to contribute | **No.** There is no contribution guide |
| 32. Get to the repositories | Yes |

## The largest gaps

1. **Memory.** Without a heap and ownership, Mend cannot make its main promise, that a function never allocates.
2. **Calling C with text.** Arrays of numbers and bytes work. Text, smaller numbers and functions that change a number of the caller need a small adapter in C.
3. **Proof that people can use it.** The [usability tasks](../usability) are ready, and no session has been held.
4. **One machine.** Every measurement is from one Apple M2 that was not idle.
5. **Tools.** No language server, so an editor shows no errors while typing. (Added later: `mendlang serve`.)

## Found and fixed during the audit

- The playground skipped the contract check. It ran programs that the real compiler rejects.
- Revim described a change in one file without naming the functions that changed.

## Found and not fixed

- [README](../README.md), the brand pages and experiment 001 link to an older site with older content. They should point at the new address once it exists.
- The compiler's `main` branch and the copy here are the same only right after an update. `python3 workspace.py compare` in the folder that holds both shows the difference.
- The original checklist of 43 points was not found, so nothing here is measured against it.
- Revim was checked through its own tests and in a browser. Its map of a Mend program was not tried inside the VS Code window.

## Where to find things

One document for each subject. These replace the separate files that the plan lists.

| Subject | Document |
| --- | --- |
| Status, gaps and acceptance | This page, [STATUS](STATUS.md) and [capabilities.json](capabilities.json) |
| Comparison with other languages | [SCORECARD](SCORECARD.md) and the [Blood study](BLOOD-STUDY.md) |
| Purpose and open research questions | [GOALS](GOALS.md), [RESEARCH](RESEARCH.md) and the [RFCs](rfcs) |
| Architecture | [Mend](ARCHITECTURE.md) and [Anvil](https://github.com/medevilunknown/ANVIL/blob/main/docs/architecture.md) |
| Decisions | [Mend](DECISIONS.md) and [Anvil](https://github.com/medevilunknown/ANVIL/blob/main/docs/DECISIONS.md) |
| Limits | The `limitations` of each entry in [capabilities.json](capabilities.json) |
| How the map gets its data | [Anvil's graph](https://github.com/medevilunknown/ANVIL/blob/main/docs/architecture.md), then [Revim's reader](https://github.com/medevilunknown/revim/blob/main/packages/core/src/programs.ts) |
