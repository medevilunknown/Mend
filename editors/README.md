# Mend in editors

[VS Code](vscode) has an extension. Every other editor that speaks the [Language Server Protocol](https://microsoft.github.io/language-server-protocol/) can start the same server:

```sh
mendlang serve
```

It reads messages from standard input and writes answers to standard output, so the editor starts it, not you. For example in Neovim 0.11 or later, with `mendlang` on your `PATH`. This one is not tested:

```lua
vim.filetype.add({ extension = { mend = 'mend' } })
vim.lsp.config('mend', { cmd = { 'mendlang', 'serve' }, filetypes = { 'mend' }, root_markers = { '.git' } })
vim.lsp.enable('mend')
```

## What it can do

| | |
| --- | --- |
| Errors | Everything `mendlang check` finds, after every change. An error in an imported file appears in that file |
| Hover | The type of a variable or field. For a function: its declaration, the comment above it and its effects |
| Go to definition | Across files, and into the [library](../lib) |
| List of uses | Every place that names the same thing, also under another name from an `import`. It covers the files that are open and the files they import. Another file that uses the name is missing while it is not open |
| Completion | The names that can be used at the cursor: variables, functions, fields after a point, types, and what a file, the library or a [package](../docs/SPEC.md#packages) has for an `import` |
| Outline | Functions, tests, and structures with their fields |

It has no renaming and no formatting. While a file has a syntax error, only the errors work, and completion where the error is at the cursor.

## How it works

[`server.py`](server.py) needs only Python 3.9. It uses the compiler as it is, and the compiler reads files through a function that the server gives it. So the text in the editor counts, also if it is not saved.

- **Every open file is a program of its own,** together with its imports. It needs no `main`. The whole program is checked again after a change, and only the newest text if several changes wait. With the 463 lines of [`text.mend`](../lib/text.mend) this takes about 20 ms on an Apple M2 with Python 3.13, the median of ten changes, from the change to the answer.
- **Paths of imports** start at the folder of the main file, which the server does not know. It takes the folder of the open file, and if a file is missing there, the nearest folder above it, inside the opened project, where all of them exist.
- **Completion** works on unfinished text. The server puts a name at the cursor in a copy, tries some ways to finish the code around it, and checks the first copy that is a program. In a trial with 369 names from the programs in this repository, cut off after their first letter, the right name was among the suggestions every time. With the rest of the line missing too, it was there 359 times. An answer took 5 ms in the middle and 85 ms at most.
- **It only reads files.** It runs no program and no C compiler, and opens no network connection.

[`tests/test_server.py`](../tests/test_server.py) speaks to it as an editor does. [`tests/test_extension.py`](../tests/test_extension.py) runs the VS Code extension with it in Node, with a stand-in for VS Code itself.
