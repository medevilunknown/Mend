# RFC 0004 · Calling C

Status: Draft, implemented · Date: 2026-12-28

This fills in the part of [RFC 0001](0001-resource-contracts.md) about foreign functions. Anvil implements every step of the [order of work](#order-of-work) since [b590018](https://github.com/medevilunknown/ANVIL/commit/b590018cbab4b1eb3f7cebbaa432ab8df16e6a153a141c887c7deae84972d1cb), and the [specification](../SPEC.md#calling-c) has the rules. The library example is [a round trip through zlib](../../apps/zlib). Mend has no bytes yet, so it needs an adapter in C that copies one byte per number.

Building it showed two gaps in the comparison with the header. C turns every number into a `bool`, so 42 would have arrived as true. And a header with `int f();` accepts any arguments. Both are errors now.

## Problem

Mend can print, and that is all it can do outside its own memory. It cannot read the time, open a file or use a library that exists. Almost every such library can be called from C.

A call to C also breaks two things that Mend is built on. The compiler cannot see what the function does, so `@deny` has no answer. And C trusts whoever declares a function. We declared a C function that takes a 32-bit number as if it took a 64-bit one, and passed 5,000,000,000. It returned 705,032,703. Neither clang nor gcc gave a warning.

## Proposal

```rust
extern "stdlib.h" fn labs(n: i64) -> i64

@assume(no io)
extern "stats.h" fn stats_sum(numbers: [1000 of i64], count: i64) -> i64

@deny(io)
fn total(numbers: [1000 of i64]) -> i64 {
    return stats_sum(numbers, numbers.len)
}
```

### The header is checked

The name of the header is part of the declaration. Anvil writes a small C file that includes it, with one function for each declaration that only calls the real one. The C compiler then compares both sides, with warnings about lost values turned into errors.

We tried this by hand with clang 21 and gcc 15. Both refuse a narrower number, a wrong number of arguments, an array of another type, an array that C may change but Mend does not lend, and a result without a sign.

This proves that the types fit. It cannot prove that `count` is the right length.

### What can be passed

| Mend | C |
| --- | --- |
| `i64` | `int64_t`, or a type that holds every value of it. A result can be any type that fits in `int64_t` |
| `bool` | `bool` |
| `[N of i64]` | `const int64_t *` |
| `mut a: [N of i64]`, [lent](0003-changing-in-place.md) | `int64_t *` |

Text, structures, pointers that C returns and functions that C calls back come later. C must not keep the address of an array after the call returns. Nothing checks that.

### Effects

The compiler does not know what a foreign function does. So any `@deny` on the way to it fails, unless its declaration makes a claim:

| Result | When | Build |
| --- | --- | --- |
| Verified | No foreign function is reachable, and no denied effect | Passes |
| Trusted | Every foreign function that is reachable has an `@assume` for the denied effect | Passes. `anvil effects` lists the claims |
| Unknown | One has no such claim | Fails with a new error, E0401, and the way there |
| Violated | A denied effect is reachable in Mend code | Fails with E0400, as today |

`@assume` is only allowed on `extern fn`. A Mend function is checked, so there is nothing to assume.

### Claims are tested

A test build watches each call that claims `no io`. It points standard output and standard error at an empty file for the length of the call and then looks whether something was written. If so, the program stops and names the function.

We tried this in C. It caught `printf` and a direct `write`, and added about 1.7 µs to each call on an M2.

It does not see everything:

- Writing to another file or to the network is not noticed.
- Only calls that happen are tested. The report has to say how many: "held in 40,000 calls".
- Output from another thread in the same moment would be blamed on the call.
- `arithmetic`, `recursion` and `copy` cannot be watched like this. A claim about them stays untested, and the report says so.

### Building

`anvil build program.mend --with stats.c --lib m` compiles C files and links libraries. The compiler does not read these names from the source. A program that you download cannot choose what gets linked.

The interpreter and the playground cannot call C. They stop with an error that names the function.

## What stays safe

A program without `extern` keeps every promise of the [specification](../SPEC.md). With it, C code can write anywhere, use up the stack or end the process. No check in Mend can prevent that. `anvil effects` therefore lists every foreign function that a program can reach.

## Costs

- **Run time:** one extra call at most, which the C compiler can often remove. Not measured.
- **Compile time:** the headers have to be read. Not measured.
- **Testing Anvil:** generated programs are compared with the interpreter, and that does not work for foreign calls. They need tests of their own.
- **Readers** learn `extern`, `@assume` and the difference between unknown and violated.

## Alternatives

- **Do nothing.** Then each thing a program needs has to be built into Mend.
- **Declare without a header.** Shorter, and [how Rust does it](https://doc.rust-lang.org/reference/items/external-blocks.html). A wrong declaration is not noticed, as in the example at the top. Rust marks such blocks `unsafe` for this reason.
- **Read the header and create the declarations.** Zig and [cgo](https://go.dev/wiki/cgo) do this. It saves writing, but the compiler has to understand C.
- **Mark each call `unsafe`.** It shows where the risk is, but not what the function does. An `@assume` says that, and part of it can be tested.
- **A list of allowed symbols.** [Blood asks for one](https://github.com/anomalyco/blood/blob/v0.0.25/docs/guide/ffi.md), and packages need permission to call C. That is worth another look when Mend has packages.

## Open questions

1. **Is `no io` the right claim?** For a C function people will mean "touches nothing outside", and the test only sees standard output and standard error. A narrower name might be more honest.
2. **How are smaller C types written?** Many C functions take an `int`. Rejecting them all is safe and annoying. A checked conversion could stop the program if the number does not fit.
3. **Text.** Mend's text can contain a zero byte, and C ends text at the first one. Copy, check or refuse?
4. **Should `alloc` come with this?** C is the only place where a Mend program could allocate today, and a test build could count calls to `malloc`. That would make the first real `@deny(alloc)`.

## Order of work

1. `extern fn` with numbers, `--with` and `--lib`, in both Anvil versions.
2. Unknown and trusted results, `@assume`, and E0401.
3. Test builds that watch the claims. *Finished when* a false `@assume(no io)` is caught.
4. Arrays, and one example that uses a real library.
