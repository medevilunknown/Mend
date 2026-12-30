# RFC 0001 · Resource contracts

Status: Draft, implemented in part · Date: 2026-12-27

| Part | State |
| --- | --- |
| `@deny` for `io`, `arithmetic` and `recursion`, with the path in the error | [In the language](../SPEC.md#contracts) since Anvil [`bb5626e`](https://github.com/medevilunknown/ANVIL/commit/bb5626e79e858c30a3bc4189f8f7352d672cdbb87181a6f75f1361c5b67a8ea2) |
| `alloc` and `free` | [In the language](../SPEC.md#contracts) since Anvil `0574cb7`, with the heap from [RFC 0006](0006-memory.md) |
| Foreign functions, `@assume`, and the results Trusted and Unknown | Draft. There are no foreign calls yet |
| Function values, modules | Draft. Neither exists yet |

## Problem

A frame update must not allocate. The function looks clean, but a helper three calls away starts using a temporary buffer. Tests still pass, and the cost appears later as a slow frame. [Experiment 002](../../experiments/002) reproduces this.

## Proposal

A function can deny effects:

```rust
@deny(alloc)
fn update(count: i64) {
    step(count)
}
```

The compiler infers which effects each function can reach. A contract is checked against that set, and the error names every call on the shortest path to the cause.

Foreign functions have unknown effects unless their declaration makes a claim:

```rust
extern fn wind(count: i64)                 // unknown, rejected inside @deny(alloc)
@assume(no alloc) extern fn clamp(count: i64)  // trusted, not checked
```

Each contract has one result:

| Result | Meaning | Build |
| --- | --- | --- |
| Verified | Everything reachable was analyzed and has no denied effect | passes |
| Trusted | The same, but relying on at least one `@assume` | passes, listed in a report |
| Unknown | Something reachable was not analyzed | fails |
| Violated | A denied effect is reachable | fails |

Unknown and Violated both fail, but they need different fixes, so the diagnostics differ.

**The check runs before optimization.** In experiment 002 one function allocates at `-O0` and not at `-O2`, because the optimizer removes an unused buffer. A contract that passes or fails with the optimization level would be a poor promise. The cost is that some code is rejected even though its final binary never allocates.

A contract is about reachable code, not execution. A denied call behind a condition that is always false is still a violation.

## Alternatives

- **Clang** checks [`nonallocating` and `nonblocking`](https://clang.llvm.org/docs/FunctionEffectAnalysis.html) in C and C++. It infers effects only for functions defined in the same translation unit, and rejects others unless annotated. Its warnings do not separate unknown from violated.
- **RealtimeSanitizer** [detects violations at run time](https://clang.llvm.org/docs/RealtimeSanitizer.html), so it covers only paths that execute.
- **Allocators as parameters.** A function without an allocator argument cannot allocate through one. This needs no analysis, but does not cover foreign code or other effects.

## Open questions

1. Which effects come first? Allocation is measurable now. Blocking needs a precise definition.
2. How do function values carry effects? They probably need to be part of the function's type.
3. Are inferred effects part of a library's public interface? If so, adding an allocation is a breaking change.
4. Should `free` count as `alloc`? Clang rejects it in `nonallocating` functions. The prototype permits it.

## Proposed answers

Added after the [Blood study](../BLOOD-STUDY.md). The first one is implemented. The others are not decided. Comments are welcome in [issue 7](https://github.com/medevilunknown/Mend/issues/7).

1. **Start with `io`, `arithmetic` and `recursion`.** They exist in the language now, so contracts can be built and tested before there is a heap. `alloc` follows with the heap. Blocking waits for a definition.
2. **Function values carry their effects in their type.** Until that exists, a call through a value is unknown.
3. **Public effects are part of the interface and are written down.** Inside a module they are inferred. An edit that adds one gives an error at that function, not in its callers.
4. **`free` is an effect of its own.** It can take a lock or an unpredictable time, but it does not use more memory. `@deny(alloc, free)` covers both.

An `@assume` should also be tested: a test build watches the foreign call and fails if the assumption is false.
