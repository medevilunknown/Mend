# Working on Mend

Mend uses .mend source files. Anvil is its compiler. The Python bootstrap translates one main function with print calls to C11. The research goal is to surface hidden allocation, waits and device transfers through dependency changes.

Read README.md, compiler/anvil.py and tests/test_anvil.py. Run commands from the root. Use python3 -m unittest discover -s tests and python3 compiler/anvil.py run examples/main.mend. Verify good and bad input for each syntax change. Keep check free of program execution.

Develop compiler changes in https://github.com/medevilunknown/ANVIL first. This repository carries a pinned snapshot for offline use. Update compiler/anvil.py, tests/test_anvil.py and examples together after testing upstream. Record the revision in README.md.

For benchmarks keep original CSVs intact. Document host, command, inputs, correctness checks and raw measurements. Separate compiler guarantees, foreign assumptions and measured costs. Never present the C baseline as Mend performance. Blog source lives under blog. Publication is separate from a Git commit.

## Public engineering journal

For substantial changes in either project, follow docs/JOURNAL.md. Maintain the Vercel site in blog/ and prepare a reproducible article for readers. Verify deployment status separately from Git pushes.
