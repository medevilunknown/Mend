---
number: 003
topic: Experiment
date: 2026-12-27
title: The allocation three calls away
description: A clean-looking function starts using the heap. Can a tool find out why, and can it be sure?
---
Here is a function that moves particles in a game. It runs every frame, so it must not ask the system for memory.

```c
void update(float *x, int n) {
  step(x, n);
  smooth(x, n);
}
```

Does it allocate? You cannot tell. You have to open `smooth`, which calls `scratch`, which calls `malloc`. Somebody added that last call on a quiet afternoon and every test still passed.

We want Mend to catch this. Before designing anything, we tried it on C.

## Follow the calls

The idea fits in a paragraph. List which functions each function calls. Start at `update` and walk outward, nearest calls first. If you reach `malloc`, the promise is broken, and the way you came is the explanation.

```text
VIOLATED  update_smooth
  update.c:52 calls smooth
    update.c:20 calls scratch
      update.c:16 calls malloc
```

Walking nearest first means the path is as short as possible. Remembering where you have been means that recursion does not trap you in a circle.

The hard part is what to say when you cannot see further. A closed library is just a name. A function pointer is not even that. We gave those their own answer: **unknown**. It means “I could not check”, which is different from “I found a problem”.

## Do not trust it yet

We wrote eight small update functions and compared three sources. One was our prototype, reading only that file. One was clang, whose `-Wfunction-effects` warning already checks a similar promise for C and C++. The third simply counted allocations while the code ran.

| Function | Prototype | Clang | Counted |
| --- | --- | --- | ---: |
| Works in place | verified | no warning | 0 |
| Allocates directly | violated | warning | 1 |
| Allocates three calls down | violated | warning | 1 |
| Calls a library that allocates | unknown | warning | 1 |
| Calls a library that does not | unknown | warning | 0 |

Two things stand out.

**Clang found every problem.** If you write C or C++, use it today. What the prototype adds is detail: the whole path instead of the first step, and a separate answer for what it could not see.

**The two libraries look the same from outside.** Only one allocates. When we let the prototype read the library’s source, both unknowns were settled correctly.

## The one that changed its mind

One function allocates a buffer, never uses it, and frees it.

```c
float *unused = malloc(n * sizeof(float));
free(unused);
```

Without optimization, the prototype says violated and we count one allocation. With `-O2`, the prototype says **verified**, and we count zero. Both answers are right. Clang noticed that nobody reads the buffer and deleted it.

So does this function allocate? It depends on a compiler flag. That is fine for a program and bad for a promise. A teammate who builds with different settings would get a different answer about the same source.

Our [draft proposal](/research/resource-contracts/) therefore checks promises before optimization. It will reject some code whose final binary never allocates. In exchange, the answer depends only on what you wrote.

## What we do not know

Eight tiny functions cannot show how often this would complain about good code in a real project. A path to `malloc` may sit behind a condition that is never true, and the tool would still object. The prototype reads C, and nothing in Mend enforces this today. Mend cannot even allocate yet.

*Update, 30 December:* it can now, and `@deny(alloc)` rejects a Mend version of `update` with [the way to the allocation](/mend/docs/#contracts). The answer to the question at the end is `@assume(no alloc)`: the promise is then reported as trusted, not verified.

## Run it

You need Python 3.9 or newer and clang, on macOS or Linux. We used Apple clang 21 on an M2.

```sh
git clone https://github.com/medevilunknown/Mend.git
cd Mend/experiments/002
python3 effects.py
python3 effects.py --with-vendor
```

The first command exits with status 1, because the broken promises are there on purpose.

[Method, full table and limits](../../experiments/002/README.md) · [Data](../../experiments/002/results.csv) · [Clang’s documentation](https://clang.llvm.org/docs/FunctionEffectAnalysis.html)

**Next question:** if a library declares that it does not allocate, how should Mend show that it is trusting someone?
