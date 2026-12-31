# RFC 0012 · Enumerations

Status: Draft · Date: 2026-12-31

All three steps work: cases with and without fields, cases that own arrays, `match`, `match move` and `==`, as in the [specification](../SPEC.md#enumerations). [`unpack`](../../apps/unpack) uses cases that own arrays to refuse damaged files. The [questions](#decisions) are decided as suggested.

## Problem

Some values are one of a few cases: a search finds a place or nothing, and a reader is inside quotes or not. Mend had no type for this. Programs used numbers and flags, and the compiler could not tell when they are wrong. Three examples, tried with Anvil `399913c`:

- **A number that means nothing.** The package [`csv`](../../shared/csv/csv.mend) keeps where it is as a number from 0 to 4, and a comment says what each one means. We changed one `table.state = 3` to `5`. `mendlang check` accepts it. A test found the mistake, but only because somebody had written that test.
- **An answer that is not there.** This prints `0`, as if 25 were the first number:

  ```mend
  struct Found { found: bool, at: i64 }

  fn find(numbers: [i64], wanted: i64) -> Found {
      let mut i = 0
      while i < numbers.len {
          if numbers[i] == wanted { return Found(found: true, at: i) }
          i = i + 1
      }
      return Found(found: false, at: 0)
  }

  fn main() {
      let numbers = [10, 20, 30]
      print(find(numbers, 25).at)
  }
  ```

  `Parsed` in `lib/text.mend` had the same shape, and nothing made its callers look at `good`. Since the second step it is an enumeration.
- **A case that was forgotten.** If the reader gets a sixth state, no message names the places that have to handle it.

## Proposal

An enumeration is a type with named cases. A case can have fields:

```text
enum State { start, inside, quotes, after_quote, after_return }

enum Found { at(place: i64), nothing }

fn find(numbers: [i64], wanted: i64) -> Found {
    let mut i = 0
    while i < numbers.len {
        if numbers[i] == wanted { return Found.at(place: i) }
        i = i + 1
    }
    return Found.nothing
}

fn main() {
    let numbers = [10, 20, 30]
    match find(numbers, 25) {
        at(place) { print(place) }
        nothing { print("not there") }
    }
}
```

- **A value is written with its type,** `State.quotes` or `Found.at(place: i)`. Fields have names, as in a structure.
- **`match` runs the block of the case that the value has.** Every case must be there once, or an `else { }` at the end stands for the rest. So a new case is an error at each `match` without `else`.
- **Fields are only reachable inside their case.** `at(place)` gives the field `place` as a name that cannot be changed. All fields of the case are listed, by their names. There is no `found.place` outside, so the second example above cannot be written.
- **`==` and `!=` compare two values of an enumeration without fields.** For one with fields, `match` is the way. There is no order, so `<` is an error.
- **They are values,** like structures. They can be in structures and arrays, be passed and returned, lent with `mut`, and marked `pub`. A copy counts for `@deny(copy)` as one of a structure does.
- **No number behind it.** Neither `i64(State.start)` nor the way back exists. `print` does not take one.
- An enumeration has 1 to 256 cases and cannot contain itself, because it has a fixed size.

After a `match` in which every block returns, a function needs no other `return`.

## Errors

| Program | Message |
| --- | --- |
| A `match` without `nothing` | `E0210`: this match of Found also needs nothing, or else |
| A case twice, or `else` with nothing left for it | the second one, or the `else`, can never run |
| `State.quote` | `State` has no case `quote`, did you mean `quotes`? |
| `found.place` | fields of a case are only reachable in `match` |
| `Found.nothing == found` | an enumeration with fields cannot be compared, use `match` |
| `table.state = 3` | expected State, found i64 |

## Costs

- **Memory:** a value without fields takes one byte. With fields, it is one byte for the case and room for the fields, plus what alignment adds. This proposal first said that the room is that of the largest case. It can be more: cases share room only for fields of the same type, so that no stage of the compiler has to know bytes with two meanings. `Found` takes 16 bytes in C, as many as the structure above. `enum A { a(x: i64), b(y: f64) }` takes 24 and not 16.
- **Time:** a `match` becomes comparisons of one byte, one after the other. `csv` compares its state for each byte, and `summary` [takes as long as before](../../apps/README.md#with-names-for-states): 2.2% more with clang and 0.4% less with gcc, on a machine where an unchanged program differed by up to 6.2%. A first version was 15% slower, because of how its steps were ordered. With `read_number` as an enumeration with fields, `summary` [takes as long as before](../../apps/README.md#with-a-number-or-nothing) too.
- **Two new keywords,** `enum` and `match`. No program in either repository uses them as names. Others would have to rename theirs.
- **No common type for "a value or nothing".** That needs generics. Until then each file declares its own `Found`.

## Alternatives

- **Named numbers,** as in C: `State.quotes` is 2. This is easier to build and makes code readable. It still accepts 5, and does not help with an answer that is not there.
- **Only a value that may be missing,** as in `i64?`. It solves the second example and neither of the others.
- **Values that must be looked at,** so that ignoring `good` is an error. That needs a rule for what counts as looking, and `if number.good { }` would pass.
- **Do nothing,** and rely on tests. They found the wrong number here. They do not help the next person who adds a case.

## Decisions

All five were decided as suggested, on 2026-12-31. The last one came up after the first two steps.

1. **Is the type written before a case?** Suggested: yes for a value, `State.quotes`, and no in a `match`, where the type is known. The other choice, plain `quotes`, is shorter, but a reader has to search for where it comes from, and two enumerations in one file could not share a case name.
2. **Can a `match` leave cases to `else`?** Suggested: yes. It is honest about "the rest", and code with 20 cases needs it. The cost is that a new case goes there without a message. The other choice is to list every case always.
3. **Does `match` give a value?** `let n = match … ` would be shorter in places. Suggested: not at first. `if` gives none either, and both should change together.
4. **Can a case own an array?** For example `text(bytes: [u8])`. Suggested: as a last step. What has to be freed then depends on the case, so the second check of ownership has to learn it. Until then it is an error with its own message.
5. **What happens to an array inside a case during a `match`?** Take `enum Line { text(bytes: [u8]), end }`. Suggested:

   - `match line { text(bytes) { … } … }` only looks. Nothing is copied. `line` keeps the array, and cannot be changed or given away inside that block.
   - `match move line { text(bytes) { … } … }` gives the array to the block. The block can keep it or pass it on with `move`. Otherwise it is freed at the end of the block. `line` cannot be used afterwards.

   The other choice is to copy the array each time. That is one rule fewer to learn, but a `match` would then reserve memory without a word for it in the source.

## Order of work

Each step goes to Anvil first, in Python and Rust, with programs that must run and programs that must be rejected.

1. Done. **Cases without fields,** with `match`, `else`, `==` and the language server. *Finished when* `csv` uses `State`, the change from 3 to 5 is rejected, and `summary` is measured before and after.
2. Done. **Cases with fields.** *Finished when* the search above runs, and `read_number` in the library gives back a number or nothing. A limit that showed up: fields keep their names in a `match`, and names cannot repeat, so a `match` inside another one cannot list the same field again. Something like `at(place: other)` could solve that later.
3. Done. **Cases that own arrays.** *Finished when* the second check rejects a missing and a double free in a `match`. Places for arrays that a case does not use hold an array without elements, so what has to be freed does not depend on the case after all. The price: the end of such a value counts as `free` in every case, so a function that takes one for good can rarely promise `@deny(free)`. An array inside a case cannot be changed in place.
