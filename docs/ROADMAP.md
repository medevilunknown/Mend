# Roadmap

Compiler work is planned in [Anvil's roadmap](https://github.com/medevilunknown/ANVIL/blob/main/docs/ROADMAP.md). Dates are left out on purpose.

**Now**

1. Decide the open questions in [RFC 0001](rfcs/0001-resource-contracts.md).
2. RFC for arrays and structures, the first data worth laying out in memory.
3. RFC for foreign functions over the C ABI.

**Next**

4. Allocation effects checked by Anvil, replacing the C prototype.
5. A `mend` command with `check`, `run` and `test`, once there is more than one file to manage.
6. A language server using Anvil's JSON diagnostics.

**Later**

7. Ownership and heap allocation. Modules and packages. A small real program, compared with an existing one.
