# Roadmap

Compiler work is planned in [Anvil's roadmap](https://github.com/medevilunknown/ANVIL/blob/main/docs/ROADMAP.md). Dates are left out on purpose. A milestone is finished only when its test passes. The [goals](GOALS.md) say what all of this is for. The reasons for this order are in the [Blood study](BLOOD-STUDY.md).

**Now**

1. **Foreign functions over the C ABI.** Numbers can be passed, declarations are compared with the header, and `@assume` makes claims about effects, as in [RFC 0004](rfcs/0004-calling-c.md). Test builds, arrays and a real library are left. *Finished when* a false `@assume` is caught by a test build.

**Next**

2. **Fewer checks.** Remove overflow and bounds checks that are proven unnecessary. *Finished when* Mend Bench shows the gain, and test builds confirm that no removed check would have stopped a run.
3. **A `mend` command** with `check`, `run` and `test`. Tests take seeds, shrink a failing input and can repeat it.
4. **A language server** using Anvil's JSON diagnostics.

**Later**

5. **Ownership and heap allocation,** with allocation as an effect. *Finished when* the denied allocation in experiment 002 is rejected by the compiler instead of a prototype.
6. **Modules and packages,** with the effects of public functions written down.
7. **A small real program,** compared with an existing one.

**Done**

- **Changing in place.** A function can change an array or structure that its caller lends, as in [RFC 0003](rfcs/0003-changing-in-place.md). An in-place sort passes `@deny(copy)`, and Mend Bench has a program with structures.
- **Copies as an effect.** `@deny(copy)` rules out hidden copies of arrays and structures. The error gives the size and the way there.
- **Structures.** Fixed size, no heap, inside arrays and the other way round. They are values: changing one never changes another.
- **Arrays.** Fixed size, with every index checked. A wrong one stops the program with its position. Passing an array to a function copies nothing.
- **Effects through calls.** Anvil reports whether each function can print, use checked arithmetic or recurse, and through which calls. The tests compare the claims with what programs do.
- **Contracts for these effects.** `@deny` rejects a program in which one is reachable, and the error shows the whole path. A contract that rests on a claim about C is reported as trusted, and `alloc` comes with the heap.
