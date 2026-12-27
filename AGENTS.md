# Working on Mend

Mend uses .mend source files. Anvil is its compiler. The Python bootstrap translates one main function with print calls to C11. The research goal is to surface hidden allocation, waits and device transfers through dependency changes.

Read README.md, compiler/anvil.py and tests/test_anvil.py. Run commands from the root. Use python3 -m unittest discover -s tests and python3 compiler/anvil.py run examples/main.mend. Verify good and bad input for each syntax change. Keep check free of program execution.

Suggested next task: add immutable string bindings and print(name). Specify scope, reject unknown and duplicate names with line and column diagnostics, add a runnable example and tests, and preserve existing programs. Keep data separate from emitted C syntax.

For benchmarks keep original CSVs intact. Document host, command, inputs, correctness checks and raw measurements. Separate compiler guarantees, foreign assumptions and measured costs. Never present the C baseline as Mend performance. Blog source lives under blog. Publication is separate from a Git commit.
