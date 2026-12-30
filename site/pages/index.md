---
url: /
title: Mend and Anvil
description: A small systems language and its compiler, built in public with reproducible experiments.
---
# See what your code costs

<p class="lead">Mend is a programming language that aims to make memory, waiting and data movement visible. Anvil is the compiler behind it. Both are early, and everything we claim here can be run again.</p>

<p class="actions"><a href="/playground/">Open the playground</a><a href="/mend/install/">Install Mend</a></p>

<div class="products"><a class="product" href="/mend/"><div class="mark">{{knot}}</div><h2>Mend</h2><p>The language. Functions, strict types and arithmetic that stops instead of giving a wrong answer.</p><b>Explore the language</b></a><a class="product dark" href="/anvil/"><div class="mark">{{anvil}}</div><h2>Anvil</h2><p>The compiler. Follow a program from source text to a typed representation, C and a native binary.</p><b>Look inside the compiler</b></a></div>

## A small program, inside and out

<div class="pair"><div><p>What you write</p>

```mend
fn next(n: i64) -> i64 {
    if n % 2 == 0 { return n / 2 }
    return n * 3 + 1
}

fn main() {
    let mut n = 27
    let mut steps = 0
    while n != 1 {
        n = next(n)
        steps = steps + 1
    }
    print(steps)
}
```

</div><div><p>What Anvil makes of <code>next</code></p>
{{ir}}
</div></div>

Starting from 27, it takes 111 steps to reach 1. On the right, each instruction keeps the line and column it came from, and `effects: trap` marks the arithmetic that may stop the program. Try both views in the [playground](/playground/).

## Latest notes

{{latest}}

## Where things stand

Mend can express small programs today. It has arrays, structures, programs of several files and memory that the compiler frees, but no lists or text operations. Its [contracts](/promises.html) cover printing, checked arithmetic, recursion, copies and allocation, but not waiting. The [roadmap](/roadmap/) says what comes next.
