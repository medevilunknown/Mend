---
number: 011
topic: Language
date: 2026-12-28
title: Who else changed the player?
description: Mend has structures now. Changing one never changes another, and a forgotten field is an error.
---
Ada has 100 health. She takes a hit of 30. What does this Python program print?

```python
class Player:
    def __init__(self, name, health, coins):
        self.name = name
        self.health = health
        self.coins = coins


def hit(player, damage):
    player.health = player.health - damage
    return player


ada = Player("Ada", 100, 5)
after = hit(ada, 30)
print(after.health)
print(ada.health)
```

It prints 70 twice. `after` and `ada` are two names for one player, so the health before the hit is gone. That may be what you wanted. If you kept `ada` to show "100 → 70" on the screen, it is a bug, and the line that causes it is in another function.

## Two names, two players

Mend has structures since today. The same program:

```mend
struct Player { name: str, health: i64, coins: i64 }

fn hit(player: Player, damage: i64) -> Player {
    let mut next = player
    next.health = next.health - damage
    return next
}

fn main() {
    let ada = Player(name: "Ada", health: 100, coins: 5)
    let after = hit(ada, 30)
    print(after.health)
    print(ada.health)
}
```

```output
70
100
```

A structure is a value, like a number. `let mut next = player` makes a second player, and nothing you do to it reaches the first. A function cannot change what it was given at all. Without the `let mut next` line, `player.health = 70` does not compile.

The same is true at any depth. Arrays can hold structures, structures can hold arrays, and an array can hold arrays:

```mend
fn main() {
    let mut board = [3 of [3 of 0]]
    board[0][1] = 5
    print(board[0][1])
    print(board[1][1])
}
```

```output
5
0
```

In Python, `[[0] * 3] * 3` looks like the same board. Set one cell and all three rows change, because they are one row with three names.

## Every field, by name

In C, you can fill a structure by position and leave out the end:

```c
struct Player { const char *name; long health, coins; };
struct Player ada = {"Ada", 5, 100};
struct Player bo = {"Bo", 100};
```

Ada now has 5 health and 100 coins, which was meant to be the other way round. Bo has 0 coins. Apple clang 21 with `-Wall -Wextra` warns about Bo and says nothing about Ada. It cannot know.

Mend asks for each field by name, so the order does not matter. Nothing gets a default:

```text
player.mend:4:15: error[E0301]: Player also needs coins
  4 |     let ada = Player(name: "Ada", health: 100)
    |               ^^^^^^
player.mend:1:8: note: defined here
  1 | struct Player { name: str, health: i64, coins: i64 }
    |        ^^^^^^
```

If you add a field next month, the compiler lists every place that has to change.

## What it costs

Making a second player means copying the first. For three fields that is nothing to worry about. For a structure that holds a thousand players, it can be most of the work.

Calling `hit(ada, 30)` copies nothing by itself. The function gets the address, which is safe because it cannot change the player. The copies are in `let mut next = player` and in handing back the result, and right now nothing in Mend points at them. That is the next step: [`@deny(copy)`](/research/arrays-and-structures/#copies-are-an-effect), a promise that a function makes no copies, checked by the compiler. It was a proposal when we wrote this. *Update, the same day:* [it works](/one-line.html).

## How we tested it

- Two versions of the compiler, in Python and in Rust, must write the same C and the same errors for every test program.
- The program generator now invents structures, puts them into each other and changes them. In 120 new programs, the interpreter and the compiled program agreed on every byte.
- We ran 48 programs with tools that watch for wrong memory access. They found nothing.
- We put nine mistakes into the compiler on purpose. The tests caught eight. The ninth got the space between fields wrong, so we added a test that asks the C compiler for the size of random structures. Now all nine are caught.

## What is missing

Structures have no methods and cannot be compared with `==` or printed. A structure cannot contain itself, so there are no lists or trees until Mend has a heap. A function cannot change a structure in place, so it returns a new one, as `hit` does.

[The rules](/mend/docs/#structures) · [The change](https://github.com/medevilunknown/ANVIL/pull/21) · [Try it in the playground](/playground/)
