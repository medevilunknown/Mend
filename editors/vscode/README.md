# Mend for VS Code

For [Mend](https://github.com/medevilunknown/Mend), an experimental systems language that compiles to native code.

- **Errors while you type,** with the places they refer to. Broken promises such as `@deny(io)` are errors too. Text that you have not saved yet counts, also in imported files
- **Hover** shows the type of a name. For a function it shows the declaration, the comment above it and its effects
- **Go to definition** works across files and into the library
- **Find all references** lists the uses of a name in the files that are open and the files they import. Files that are not open can have more
- **Completion** of variables, functions, fields, types and imports
- **Outline** of functions, structures and enumerations
- Colours, bracket matching, comment toggling, indentation and a file icon

There is no renaming yet, and the extension does not run your code. For that, use the [`mendlang` command](https://github.com/medevilunknown/Mend#quick-start).

The icon appears when your file icon theme has no icon of its own for `.mend` files.

## Install

It is not on the Marketplace yet. From a copy of the [repository](https://github.com/medevilunknown/Mend):

```sh
python3 editors/vscode/package.py
```

This prints the path of a `.vsix` file. In VS Code, open the Command Palette, choose **Extensions: Install from VSIX...** and select it.

## The setting

The extension starts the command `mendlang`, which needs Python 3.9 or later. If VS Code does not find it, write the full path of the file `mendlang` from your copy of the repository in the setting `mend.command`, and reload the window. A project cannot change this setting, because it names a program that runs on your computer.

Without the command, the colours still work.

To work on the extension itself, open the `editors/vscode` folder in VS Code and press F5.
