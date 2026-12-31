# RFC 0005 · Bytes

Status: Draft · Date: 2026-12-28

Anvil implements this since [fc461bf](https://github.com/medevilunknown/ANVIL/commit/fc461bf52c16972c8e8e58e87d6b3021cf4214a881d3585aa63f7139396aa8b3), and the [specification](../SPEC.md#bytes) has the rules. It follows from the first two [applications](../../apps) in Mend. The next section describes them as they were before.

## Problem

Files, text and most C libraries work with bytes. Mend has only 64-bit numbers. So the [zlib example](../../apps/zlib) needs a C file that copies every byte into a number and back, and [`wc`](../../apps/wc) keeps a block of 64 KB in 512 KB of memory.

The type is also missing from the program. Nothing stops a Mend program from writing 300 where C expects a byte. The zlib adapter has to look for that itself.

## Proposal

A new type `u8` holds a whole number from 0 to 255 and takes one byte:

```rust
extern "input.h" fn read_input(mut bytes: [65536 of u8], room: i64) -> i64

fn count_lines(block: [65536 of u8], size: i64) -> i64 {
    let mut lines = 0
    let mut i = 0
    while i < size {
        if i64(block[i]) == 10 { lines = lines + 1 }
        i = i + 1
    }
    return lines
}

fn main() {
    let mut block = [65536 of u8(0)]
    print(count_lines(block, read_input(mut block, block.len)))
}
```

- **`u8(n)` makes a byte from an `i64`.** If the number does not fit, the program stops with `trap: number does not fit in u8 at LINE:COLUMN`. If it is a literal, the program is rejected.
- **`i64(b)` makes a number from a byte.** It always works.
- **No arithmetic on bytes.** `b + 1` is an error that suggests `i64(b) + 1`. So there is no question what happens after 255.
- **Two bytes can be compared,** with `==`, `!=`, `<`, `<=`, `>` and `>=`. A byte and a number cannot.
- **`print` accepts a byte** and prints the number.
- **In C it is `uint8_t`.** An array of `u8` is passed as `const uint8_t *`, or with `mut` as `uint8_t *`. That is what `unsigned char *` means on the systems Anvil supports, and what zlib takes.

Nothing is converted without saying so. That is how `i64` and `bool` work today.

## Errors

| Program | Result |
| --- | --- |
| `let b: u8 = 10` | E0300: expected u8, found i64, convert it with u8(...) |
| `b + 1` | E0300: expected i64, found u8, convert it with i64(...) |
| `u8(300)` | E0310: 300 does not fit in u8, which goes from 0 to 255 |
| `u8(true)` | E0300: expected i64, found bool |
| `u8(n)` where `n` is 300 | Stops with status 101 |

## Costs

We changed the C code of `wc` by hand to use bytes, and counted 64 MB of text. Apple M2, median processor time of 11 runs while other programs were running:

| Compiler | Numbers | Bytes |
| --- | ---: | ---: |
| clang 21 | 183 ms | 171 ms |
| gcc 15.2 | 166 ms | 136 ms |

*Measured after building it:* with gcc `wc` went from 143 to 129 ms, about the same as C. With clang the time did not change, 157 and 156 ms. The [results](../../apps/wc/README.md#before-mend-had-bytes) are next to the program.

- **Memory:** 1.4 MB instead of 1.9 MB for the whole program. The block itself is eight times smaller.
- **Time:** a small gain at best. **Bytes do not close the gap to C,** which takes 33 ms with clang.
- **Safety:** `u8(n)` is one more check that can stop a program. Anvil leaves it out where it can never fail, as in `u8(n % 256)` when `n` is not negative.
- **Readers** see `i64(...)` around most uses of a byte. That is the price of having no hidden conversion.
- **Existing programs:** `u8` and `i64` become names that a function cannot have.

## Alternatives

- **Do nothing.** Every library needs an adapter, and every byte takes eight.
- **Convert bytes to numbers silently.** No value is lost, and `block[i] == 10` would work. But then `let x = block[i]` needs a rule for its type, and so does every later number type.
- **Give literals the type that fits,** so that `block[i] == 10` works while everything else stays explicit. This is the strongest alternative, see question 1.
- **Arithmetic that wraps around,** as in C and Go. Useful for checksums and wrong nearly everywhere else.
- **All sizes at once,** from `i8` to `u64`. Two real programs asked for bytes, and none has asked for the others.

## Open questions

1. **Should a literal become a byte by itself?** `if block[i] == 10` reads better than `if i64(block[i]) == 10`. It also means that `10` has no type of its own. *Decided for now:* no, everything is written out. Allowing it later breaks no program, and taking it back would. A [usability session](../../usability) could show what people expect.
2. **Is a failed conversion an effect?** A wrong index is not, and stops the program too. *Decided:* no. The same rule applies, so `@deny(arithmetic)` allows `u8(n)`.
3. **Text.** A `str` is made of bytes already. `s.len` and `s[i]` as `u8` would be small steps after this one. *Answered in December 2026:* it is `s.bytes`, a `[u8]` that cannot change, so that nobody takes a byte for a character.
4. **Bits.** File formats and checksums need shifts and masks. Should they work on `i64` only? *Evidence from 31 December 2026:* [`unpack`](../../apps/unpack#compared-with-c) needs them for gzip files. The same steps in C take 1.7 to 1.8 times as long without them.

## Order of work

All three steps are done.

1. `u8`, both conversions, comparisons and arrays, in both Anvil versions.
2. Arrays of `u8` and single bytes as arguments and results of C functions.
3. Remove the copying in both applications, and measure `wc` again. *Finished when* the zlib example passes its arrays to zlib without copying them.
