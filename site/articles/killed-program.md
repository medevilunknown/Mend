---
number: 006
topic: Compiler
date: 2026-12-27
title: Why did macOS kill our new program?
description: Rebuild a program while the old one is running, and the new one dies before its first line. The compiler was not to blame, but the way it copied a file was.
---
The Rust version of Anvil can now build and run Mend programs by itself. While writing its `build` command we tried something ordinary: start a program that never ends, change the source, build again, run the new one.

```text
build/t
zsh: killed     build/t
```

No output and no error from Anvil. The new program was killed before it did anything.

## It was not the new compiler

The Python version of Anvil did the same thing. It had done so since we added `build`, and nobody had rebuilt a program while it was running. So we took Anvil out of the picture. Two small C programs are enough:

```sh
echo 'int main(void) { for (;;) {} }' > old.c
printf '#include <stdio.h>\nint main(void) { puts("new"); }\n' > new.c
cc old.c -o old
cc new.c -o new

cp old app
./app &
cp new app
./app
```

On an Apple M2 with macOS 26.5, the last line ends with status 137, which means the system killed it. On Linux you would see a different problem: the second `cp` is normally refused, because the file is in use.

Stop the loop afterwards with `kill %1`.

## What the crash report says

```text
"signal": "SIGKILL (Code Signature Invalid)"
```

On Apple’s own processors, every program must carry a signature that matches its contents. The C compiler adds a simple one for you.

`cp` does not make a new file when the name is already taken. It opens the old file and writes new contents into it. We think that is where it goes wrong: the system had already checked this file for the running program, and the contents changed under it. The file on disk was fine. `codesign` called its signature valid, and the same copy worked once the old program had ended.

## The fix is a rename

Write the new program under another name, then rename it over the old one:

```sh
cp new app.partial
mv app.partial app
```

Now `app` is a different file that happens to have the same name. The old program keeps running from the old file, which disappears when it ends. The new one starts normally.

Both versions of Anvil build this way now, and a test rebuilds a program while the old one is running.

## The same lesson twice

For `run`, the Rust version puts the program in a temporary folder. We tried to be tidy and deleted the folder as soon as the program had started. On this Mac, programs were killed again, this time because their file was gone too early. The existing tests caught that within seconds. Now the folder stays until the program ends.

There is a price. If you interrupt `anvil run` with Ctrl-C, the Rust version leaves that folder behind. We would rather have that than a program that sometimes does not start.

**Update, later the same day:** we no longer have to choose. A small helper process now waits for `anvil` to end and then removes the folder. Ctrl-C does not reach the helper, so it can still clean up. [The change](https://github.com/medevilunknown/ANVIL/pull/16)

## Building with the Rust version

It has the same commands as the Python version, except the interpreter, and you need [Rust](https://www.rust-lang.org/tools/install) to build it:

```sh
git clone https://github.com/medevilunknown/ANVIL.git
cd ANVIL
cargo build --release --manifest-path crates/anvil/Cargo.toml
./crates/anvil/target/release/anvil run examples/primes.mend
```

For every program in our tests, it writes exactly the same C as the Python version. The Python version is still the one Mend includes, because it runs without a build step.

[How we test two compilers against each other](/two-checkers.html) · [The Rust command line](https://github.com/medevilunknown/ANVIL/blob/4596f5b974601a1c82289d7c1d4d69e426a4b7a3989802bd740bc12c33dc913f/crates/anvil/src/main.rs)
