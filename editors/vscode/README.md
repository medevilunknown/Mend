# Mend for VS Code

Colours for [Mend](https://github.com/medevilunknown/Mend) source files, with bracket matching, comment toggling, indentation and a file icon. Mend is an experimental systems language that compiles to native code.

This extension does not check or run your code. It has no error messages and no completion yet. To run a program, use the [compiler](https://github.com/medevilunknown/Mend#quick-start).

The icon appears when your file icon theme has no icon of its own for `.mend` files.

## Install

It is not on the Marketplace yet. From a copy of the [repository](https://github.com/medevilunknown/Mend):

```sh
python3 editors/vscode/package.py
```

This prints the path of a `.vsix` file. In VS Code, open the Command Palette, choose **Extensions: Install from VSIX...** and select it.

To work on the extension itself, open the `editors/vscode` folder in VS Code and press F5.
