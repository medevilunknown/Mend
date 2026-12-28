# Roadmap

Compiler work is planned in [Anvil's roadmap](https://github.com/medevilunknown/ANVIL/blob/main/docs/ROADMAP.md). Dates are left out on purpose. A milestone is finished only when its test passes. The [goals](GOALS.md) say what all of this is for. The reasons for this order are in the [Blood study](BLOOD-STUDY.md).

**Now**

1. **Changing in place.** A function that changes a large value has to return a new one, which costs a copy. Lending a variable to a call would avoid it, see question 1 of [RFC 0002](rfcs/0002-arrays-and-structures.md#open-questions). *Finished when* an in-place sort passes `@deny(copy)`, and Mend Bench has a program with structures.

**Next**

2. **Foreign functions over the C ABI.** Unknown effects unless declared. *Finished when* a false `@assume` is caught by a test build.
3. **Fewer checks.** Remove overflow and bounds checks that are proven unnecessary. *Finished when* Mend Bench shows the gain, and test builds confirm that no removed check would have stopped a run.
4. **A `mend` command** with `check`, `run` and `test`. Tests take seeds, shrink a failing input and can repeat it.
5. **A language server** using Anvil's JSON diagnostics.

**Later**

6. **Ownership and heap allocation,** with allocation as an effect. *Finished when* the denied allocation in experiment 002 is rejected by the compiler instead of a prototype.
7. **Modules and packages,** with the effects of public functions written down.
8. **A small real program,** compared with an existing one.

**Done**

- **Copies as an effect.** `@deny(copy)` rules out hidden copies of arrays and structures. The error gives the size and the way there.
- **Structures.** Fixed size, no heap, inside arrays and the other way round. They are values: changing one never changes another.
- **Arrays.** Fixed size, with every index checked. A wrong one stops the program with its position. Passing an array to a function copies nothing.
- **Effects through calls.** Anvil reports whether each function can print, use checked arithmetic or recurse, and through which calls. The tests compare the claims with what programs do.
- **Contracts for these effects.** `@deny` rejects a program in which one is reachable, and the error shows the whole path. Trusted and unknown results come with foreign functions, and `alloc` with the heap.
