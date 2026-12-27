# Roadmap

Compiler work is planned in [Anvil's roadmap](https://github.com/medevilunknown/ANVIL/blob/main/docs/ROADMAP.md). Dates are left out on purpose. A milestone is finished only when its test passes. The [goals](GOALS.md) say what all of this is for. The reasons for this order are in the [Blood study](BLOOD-STUDY.md).

**Now**

1. **Effects through calls.** Anvil reports whether each function can print, use checked arithmetic or recurse, and through which calls. *Finished when* no run in the tests does more than was claimed, and this version is pinned in Mend.
2. **Contracts.** A function can deny these effects, and the compiler rejects the program if one is reachable. Needs decisions on [RFC 0001](rfcs/0001-resource-contracts.md). *Finished when* every kind of result has corpus programs and the error shows the whole path.
3. **Arrays and structures.** Needs an RFC. Fixed size, no heap. *Finished when* a bounds error stops with a position, and Mend Bench has a program that uses them.

**Next**

4. **Foreign functions over the C ABI.** Unknown effects unless declared. *Finished when* a false `@assume` is caught by a test build.
5. **Fewer checks.** Remove overflow and bounds checks that are proven unnecessary. *Finished when* Mend Bench shows the gain, and test builds confirm that no removed check would have stopped a run.
6. **A `mend` command** with `check`, `run` and `test`. Tests take seeds, shrink a failing input and can repeat it.
7. **A language server** using Anvil's JSON diagnostics.

**Later**

8. **Ownership and heap allocation,** with allocation as an effect. *Finished when* the denied allocation in experiment 002 is rejected by the compiler instead of a prototype.
9. **Modules and packages,** with the effects of public functions written down.
10. **A small real program,** compared with an existing one.
