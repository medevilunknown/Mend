---
url: /
title: Mend and Anvil
description: A small systems language and its compiler, built in public with reproducible experiments.
---
# See what your code costs

<p class="lead">Mend is a programming language that aims to make memory, waiting and data movement visible. Anvil is the compiler behind it. Both are early, and everything we claim here can be run again.</p>

<div class="products"><a class="product" href="/mend/"><div class="mark">{{knot}}</div><h2>Mend</h2><p>The language. Functions, strict types and arithmetic that stops instead of giving a wrong answer.</p><b>Explore the language</b></a><a class="product dark" href="/anvil/"><div class="mark">{{anvil}}</div><h2>Anvil</h2><p>The compiler. Follow a program from source text to a typed representation, C and a native binary.</p><b>Look inside the compiler</b></a></div>

## A small program

```mend
fn main() {
    let mut n = 27
    let mut steps = 0
    while n != 1 {
        if n % 2 == 0 { n = n / 2 } else { n = n * 3 + 1 }
        steps = steps + 1
    }
    print(steps)
}
```

This counts the steps from 27 down to 1 and prints 111. Paste it into the [playground](/playground/), change the first number and run it in your browser.

## Latest notes

{{latest}}

## Where things stand

Mend can express small integer programs today. It has no arrays, structures, modules or heap allocation, and resource checks exist only as a [research prototype](/experiments/). The [roadmap](/roadmap/) says what comes next.
