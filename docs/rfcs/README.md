# Mend RFCs

Use an RFC for a change to syntax, semantics or a compatibility promise. Bug fixes and compiler internals do not need one.

1. Copy [0000-template.md](0000-template.md) to the next number and open a pull request with status **Draft**.
2. Discuss it there. Add counterexamples to the RFC, not only to the comments.
3. A maintainer merges it as **Accepted** or **Rejected** and records why. Rejected RFCs stay in the folder.
4. After the compiler, corpus and [specification](../SPEC.md) include it, the status becomes **Implemented** with the Anvil commit. If only some of it is included, the RFC says which parts and stays open.

| RFC | Status |
| --- | --- |
| [0001 · Resource contracts](0001-resource-contracts.md) | Draft, implemented in part |
| [0002 · Arrays and structures](0002-arrays-and-structures.md) | Draft, implemented |
| [0003 · Changing in place](0003-changing-in-place.md) | Draft, implemented |
| [0004 · Calling C](0004-calling-c.md) | Draft, implemented |
| [0005 · Bytes](0005-bytes.md) | Draft, implemented |
| [0006 · Memory that is asked for](0006-memory.md) | Draft, implemented |
| [0007 · Fractions](0007-fractions.md) | Draft, implemented |
| [0008 · Modules](0008-modules.md) | Draft, implemented |
| [0009 · Files and arguments](0009-files-and-arguments.md) | Draft, implemented |
| [0010 · The mend command and tests](0010-command-and-tests.md) | Draft, implemented |
| [0011 · Packages](0011-packages.md) | Draft, implemented |
| [0012 · Enumerations](0012-enumerations.md) | Draft, all three steps implemented |
| [0013 · Bits](0013-bits.md) | Draft, waiting for four decisions |
