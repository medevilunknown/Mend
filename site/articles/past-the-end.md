---
number: 010
topic: Language
date: 2026-12-28
title: What is past the end of an array?
description: The same small mistake gives C a believable wrong answer. Mend now has arrays, and stops.
---
Here are the steps someone walked in a week. How many were there in total?

```c
int64_t sum(const int64_t *steps, int64_t len) {
    int64_t total = 0;
    int64_t day = 1;
    while (day <= len) {
        total = total + steps[day];
        day = day + 1;
    }
    return total;
}

int main(void) {
    int64_t week[7] = {4200, 8100, 6400, 9900, 3000, 12500, 7000};
    printf("%" PRId64 "\n", sum(week, 7));
}
```

The answer is 51100. The loop is wrong: it counts the days from 1 to 7, but C counts from 0. It leaves out Monday and reads an eighth day that does not exist.

We compiled this C program four ways on an Apple M2, with all the usual warnings on. There were none. Then we ran each version four times:

| Compiler | It printed |
| --- | --- |
| gcc 15.2, `-O0` | 46900 every time |
| gcc 15.2, `-O2` | 6706132240 every time |
| Apple clang 21, `-O2` | 8521236736 every time |
| Apple clang 21, `-O0` | Four different numbers with 18 or 19 digits |

The big numbers are at least suspicious. The first line is the dangerous one. 46900 is a perfectly normal number of steps, it comes out every time, and it is wrong. Whatever lay behind the array happened to be zero.

C does not say what should happen here, so none of these compilers made a mistake.

## The same slip in Mend

Mend has arrays since today. This is the same program:

```mend
fn sum(steps: [7 of i64]) -> i64 {
    let mut total = 0
    let mut day = 1
    while day <= steps.len {
        total = total + steps[day]
        day = day + 1
    }
    return total
}

fn main() {
    let week = [4200, 8100, 6400, 9900, 3000, 12500, 7000]
    print(sum(week))
}
```

```output
trap: index out of range at 5:25
```

Line 5, column 25 is `steps[day]`. There is no answer, because there is no right one.

It does not catch everything. Leaving out Monday is also a mistake, and Mend cannot know that. If the loop had stopped one day earlier, it would have printed 46900 as well.

If you write the wrong index as a number, the program does not even compile:

```text
week.mend:3:16: error[E0305]: index 7 is outside an array of 7
  3 |     print(week[7])
    |                ^
```

## What does the check cost?

Every time a program reads or writes an element, it first compares the index with the length. Before we built this, we [measured it in C](https://github.com/medevilunknown/Mend/tree/main/experiments/003) with three programs. With checks they took between 7% less and 3% more time. The 3% came from a program in which the C compiler had proved every check unnecessary and removed it, so both versions were identical. Differences of this size are noise.

That was one busy computer and three small loops, so it rules out a large cost, not a small one. We have not compared arrays in Mend itself with C yet.

## No copies behind your back

`week` has seven numbers. It could have a hundred thousand, and then it matters what `sum(week)` does with them. In Mend, a function cannot change what it is given. So the compiler can hand over the address of the array instead of a copy, and no program can tell the difference.

`let other = week` does copy, because afterwards you may change one of them. Later, a function should be able to promise that it never does this. That is [still a proposal](/research/arrays-and-structures/).

## How we tested it

- The program generator now writes arrays. For 220 new programs, the interpreter and the compiled program agreed on every byte. Some of those programs stop at a wrong index, and they stop at the same place.
- We ran 47 programs with tools that watch for reads outside memory. They found nothing.
- We put ten mistakes into the compiler on purpose. The tests found nine. The tenth showed that a test was missing, so we wrote it.

## What is missing

The length is part of the type, so `sum` only takes seven days. Arrays cannot hold arrays, and there are no structures. An array lives on the stack, which is often 8 MB. A larger one stops the program with a message.

*Update, the same day:* arrays can now hold arrays, and there are [structures](/same-player.html).

[The rules](/mend/docs/#arrays) · [The change](https://github.com/medevilunknown/ANVIL/pull/20) · [Try it in the playground](/playground/)
