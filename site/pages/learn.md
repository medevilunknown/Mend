---
url: /mend/learn/
title: Learn Mend
description: Write, run and break your first Mend programs.
kind: document
---
# Learn Mend

You can follow along in the [playground](/playground/) without installing anything. To build native programs, [install Mend](/mend/install/) first. In short:

```sh
git clone https://github.com/medevilunknown/Mend.git
cd Mend
./mendlang run examples/main.mend
```

## Print something

Every program starts in `main`. Put this in `hello.mend`:

```mend
fn main() {
    print("Hello!")
    print(6 * 7)
    print(3 > 5)
}
```

```output
Hello!
42
false
```

`print` accepts text, whole numbers and true-or-false values, and ends the line for you. There are no semicolons.

## Name a value

```mend
fn main() {
    let width = 12
    let height = 5
    print(width * height)
}
```

```output
60
```

Try adding `width = 13` before the `print`. The compiler refuses and points at the line. Most names never need to change, so Mend asks you to mark the ones that do:

```mend
fn main() {
    let mut total = 0
    total = total + 12
    total = total + 5
    print(total)
}
```

```output
17
```

## Repeat and decide

```mend
fn main() {
    let mut n = 1
    while n <= 5 {
        if n % 2 == 0 {
            print("even")
        } else {
            print("odd")
        }
        n = n + 1
    }
}
```

```output
odd
even
odd
even
odd
```

A condition must be a `bool`. `if n { }` is an error, because Mend will not guess whether 5 means true.

## Write a function

Say what goes in and what comes out. Everything a function promises to return, it must return on every path.

```mend
fn largest(a: i64, b: i64) -> i64 {
    if a > b {
        return a
    }
    return b
}

fn main() {
    print(largest(4, 9))
}
```

```output
9
```

Remove the last `return b` and see what the compiler says.

## Keep a list

An array holds a fixed number of values of one type. Counting starts at 0:

```mend
fn main() {
    let mut steps = [4200, 8100, 6400]
    steps[2] = 9000
    let mut total = 0
    let mut day = 0
    while day < steps.len {
        total = total + steps[day]
        day = day + 1
    }
    print(total)
}
```

```output
21300
```

`[100 of 0]` makes a hundred zeros. Change `<` to `<=` and run it again. The program stops, because there is no `steps[3]`. [What is past the end of an array?](/past-the-end.html) shows what the same slip does in C.

## Keep things together

A structure is a type of your own, made of named fields:

```mend
struct Player { name: str, score: i64 }

fn main() {
    let mut players = [Player(name: "Ada", score: 3), Player(name: "Bo", score: 5)]
    players[0].score = players[0].score + 4
    let mut best = players[0]
    if players[1].score > best.score { best = players[1] }
    print(best.name)
    print(best.score)
}
```

```output
Ada
7
```

Every new `Player` needs all of its fields. Remove `, score: 5` and see what the compiler says. [Who else changed the player?](/same-player.html) is about what `best = players[1]` does.

## Lend something to a function

A function cannot change what you give it, unless you both say `mut`:

```mend
fn double_all(mut numbers: [3 of i64]) {
    let mut i = 0
    while i < numbers.len {
        numbers[i] = numbers[i] * 2
        i = i + 1
    }
}

fn main() {
    let mut steps = [10, 20, 30]
    double_all(mut steps)
    print(steps[2])
}
```

```output
60
```

Remove `mut` from the call and see what the compiler says. You can lend arrays and structures. For a number, return the new one.

## Break the arithmetic

An `i64` holds whole numbers up to 9,223,372,036,854,775,807. What happens one step later?

```mend
fn main() {
    let biggest = 9223372036854775807
    print("before")
    print(biggest + 1)
}
```

```output
before
trap: integer overflow at 4:11
```

The program stops and tells you where. Many languages would print a large negative number instead. [What does an overflow check cost?](/overflow.html) measures the price of this choice.

## Make a promise

`area` should calculate and nothing else. Say so, and the compiler checks it:

```mend
@deny(io)
fn area(width: i64, height: i64) -> i64 {
    return width * height
}

fn main() {
    print(area(12, 5))
}
```

```output
60
```

`io` stands for printing. Now add `print("measuring")` inside `area`:

```text
area.mend:1:7: error[E0400]: area denies io but can reach it
  1 | @deny(io)
    |       ^^
area.mend:3:5: note: area prints
  3 |     print("measuring")
    |     ^^^^^^^^^^^^^^^^^^
```

The promise also covers every function that `area` calls. [Can a function promise not to print?](/promises.html) has a longer example.

## Test it

A function marked with `@test` is a test. It stands next to what it checks:

```mend
import expect from system

fn area(width: i64, height: i64) -> i64 {
    return width * height
}

@test
fn area_of_a_square() {
    expect(area(5, 5) == 25)
}

fn main() {
    print(area(12, 5))
}
```

```output
60
```

Save it as `area.mend` and run the test:

```sh
./mendlang test area.mend
```

```text
area.mend  area_of_a_square  passed

1 passed
```

If you change `25` to `26`, the test fails and shows both numbers: `trap: expected 25 == 26 at 9:5`. `run` and `build` leave tests out of the program.

A test can also have parameters, such as `fn area_has_a_sign(width: i64)`. Then `mendlang test` runs it with 1,000 values of its own and shows the [smallest case that fails](/mend/docs/#tests-that-search-for-a-mistake).

## Next

Ask the compiler what it sees:

```sh
python3 compiler/anvil.py effects examples/primes.mend
python3 compiler/anvil.py emit-ir examples/primes.mend
python3 compiler/anvil.py emit-c examples/primes.mend
```

[How Anvil works](/anvil/architecture/) explains the last two. The [specification](/mend/docs/) has every rule.
