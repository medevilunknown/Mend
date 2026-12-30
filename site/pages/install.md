---
url: /mend/install/
title: Install Mend
description: From nothing to a running Mend program on macOS or Linux, with editor colours.
kind: document
---
# Install Mend

You need Git, Python 3.9 or newer, and a C compiler. Mend has no installer and changes nothing on your system: it is a folder, and you can delete it.

Only want a look? The [playground](/playground/) needs nothing.

## 1. Get the tools

On macOS, this installs Git, Python and the C compiler. Skip it if you have Xcode.

```sh
xcode-select --install
```

On Debian or Ubuntu:

```sh
sudo apt install git python3 gcc
```

On other systems, install the same three with your package manager. Nobody has run Mend on Windows yet. [Tell us](https://github.com/medevilunknown/ANVIL/issues/11) if you try.

## 2. Get Mend

```sh
git clone https://github.com/medevilunknown/Mend.git
cd Mend
./mend run examples/main.mend
```

```text
Hello, Mend!
```

## 3. Write a program

Save this as `first.mend` in the same folder:

```mend
fn square(n: i64) -> i64 {
    return n * n
}

fn main() {
    print(square(12))
}
```

```output
144
```

Run it, or build a program that works without Mend:

```sh
./mend run first.mend
./mend build first.mend
build/first
```

`./mend check first.mend` reports mistakes without running anything, and `./mend test` runs the [tests](/mend/docs/#tests) in a file. Options stand before the name of the file, and everything after it goes to your program. `./mend --help` lists them.

### Use it from any folder

This is optional. It makes one link to the folder you cloned, and deleting the link undoes it:

```sh
mkdir -p ~/.local/bin
ln -s "$PWD/mend" ~/.local/bin/mend
```

Then `mend run first.mend` works everywhere, if your `PATH` has `~/.local/bin`. The security scanner of Mend.io, which has nothing to do with this language, has a command with the same name. If you use it, choose another name for the link, such as `~/.local/bin/mend-lang`.

## 4. Errors and colours in VS Code

The extension is not on the Marketplace yet. Build it from the same folder:

```sh
python3 editors/vscode/package.py
```

It prints the path of a `.vsix` file. In VS Code, open the Command Palette with Cmd+Shift+P or Ctrl+Shift+P, choose **Extensions: Install from VSIX...** and select that file. It adds colours, brackets and a file icon.

It also shows errors while you type, suggests names, explains one when you point at it, and goes to its definition. For that it starts the `mend` command. If VS Code says that `mend` cannot be started, open its settings, search for `mend.command` and write the full path of the file `mend` in the folder you cloned.

Other editors can start `mend serve` themselves. The [notes about editors](https://github.com/medevilunknown/Mend/blob/main/editors/README.md) say what it can do.

## If something goes wrong

| You see | Do this |
| --- | --- |
| `cannot find the C compiler cc` | Repeat step 1, or run `python3 compiler/anvil.py interpret first.mend`, which does not need one |
| `git: command not found` | Repeat step 1 |
| Anything else | [Open an issue](https://github.com/medevilunknown/Mend/issues/new) with the message and your system. If you got stuck, the guide is wrong, not you |

## Next

[Learn Mend](/mend/learn/) · [Try six small tasks](https://github.com/medevilunknown/Mend/blob/main/usability/README.md) and tell us where they were confusing
