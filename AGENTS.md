# Working on Mend

Mend uses .mend source files. Anvil is its compiler. The research goal is to surface hidden allocation, waits and device transfers through dependency changes.

Read docs/NEXT-STEPS.md, docs/STATUS.md and docs/ARCHITECTURE.md. Run commands from the root. Use python3 -m unittest discover -s tests and, in experiments/002, python3 -m unittest. Keep check free of program execution.

Develop compiler changes in https://github.com/medevilunknown/ANVIL first. compiler/*.py, tests/test_anvil.py and examples/*.mend are copies of a pinned Anvil commit. Do not edit them here. A language change also updates docs/SPEC.md and editors/vscode.

For benchmarks keep original CSVs intact. Document host, command, inputs, correctness checks and raw measurements. Separate compiler guarantees, foreign assumptions and measured costs. Never present the C baseline as Mend performance. Blog source lives under blog. Publication is separate from a Git commit.

## Public engineering journal

For substantial changes in either project, follow docs/JOURNAL.md. Maintain the Vercel site in blog/ and prepare a reproducible article for readers. Verify deployment status separately from Git pushes. Pages in blog/ that load /assets/site.css are generated. Edit site/ or docs/, then run python3 site/build.py.

## Evidence for public claims
For each comparison include the revision, inputs, output checks, build flags, safety differences, warm-ups, sample counts, raw runs and limitations. Separate incremental checks, rebuilds, linking and runtime. Include losses and failures. If an algorithm changes, try it in both languages before attributing gains to the compiler. Label unavailable comparisons. Pair safety claims with rejecting and accepting examples, scope, trust boundaries and known gaps. Extend tests/test_evidence.py when adding comparison tables.
