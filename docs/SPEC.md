# Mend language specification

Version 0.1 draft, 2026-12-27. This describes what the pinned [Anvil](https://github.com/medevilunknown/ANVIL) compiler accepts and does. It can change without notice until a release. [Not in the language yet](#not-in-the-language-yet) lists what is missing.

Every rule here is covered by a program in Anvil's [conformance corpus](https://github.com/medevilunknown/ANVIL/tree/main/tests/conformance).

## Source text

A source file is UTF-8 and ends in `.mend`. Spaces, tabs, carriage returns and line feeds separate tokens and have no other meaning. A comment runs from `//` to the end of the line.

An identifier starts with an ASCII letter or underscore and continues with ASCII letters, digits and underscores. These words are reserved:

```text
fn let mut print if else while return true false
```

`i64`, `bool` and `str` are type names only where a type is expected. They can also name bindings. `deny` and the names of effects are special only in a [contract](#contracts).

## Grammar

```text
program    = function*
function   = [ contract ] "fn" name "(" [ param { "," param } [ "," ] ] ")" [ "->" type ] block
contract   = "@" "deny" "(" name { "," name } [ "," ] ")"
param      = name ":" type
type       = "i64" | "bool" | "str"
block      = "{" statement* "}"

statement  = "let" [ "mut" ] name [ ":" type ] "=" expression
           | name "=" expression
           | "print" "(" expression ")"
           | call
           | if
           | "while" expression block
           | "return" [ expression ]
if         = "if" expression block [ "else" ( if | block ) ]

expression = and { "||" and }
and        = compare { "&&" compare }
compare    = sum [ ( "==" | "!=" | "<" | "<=" | ">" | ">=" ) sum ]
sum        = product { ( "+" | "-" ) product }
product    = unary { ( "*" | "/" | "%" ) unary }
unary      = ( "-" | "!" ) unary | primary
primary    = integer | string | "true" | "false" | name | call | "(" expression ")"
call       = name "(" [ expression { "," expression } [ "," ] ] ")"
```

There are no semicolons. A statement starts with a keyword or a name, so an expression can continue on the next line. `return` takes a value unless the next token is `}`. Comparisons do not chain: write `a < b && b < c`.

An implementation may limit nesting. Anvil allows 128 levels of blocks, parentheses and expression depth.

## Types and values

| Type | Values |
| --- | --- |
| `i64` | Signed 64-bit integers |
| `bool` | `true` and `false` |
| `str` | Immutable UTF-8 text |

There are no implicit conversions. A function without `->` returns nothing, and its call cannot be used as a value.

**Integer literals** are decimal, without leading zeros or separators. `9223372036854775808` is valid only directly after a minus sign.

**String literals** use double quotes on one line. Escapes are `\"`, `\\`, `\/`, `\b`, `\f`, `\n`, `\r`, `\t` and `\uXXXX`. Characters above U+FFFF use a surrogate pair. An unpaired surrogate is rejected. A string can contain a zero byte.

## Bindings

`let` creates a binding that cannot change. `let mut` creates one that can be assigned a value of the same type. Parameters cannot be assigned. Every binding has an initial value.

```rust
let limit = 10
let mut total: i64 = 0
total = total + limit
```

A binding is visible from the end of its `let` to the end of its block. A name cannot repeat one that is already visible. Sibling blocks can reuse a name. Functions have separate names from bindings.

## Functions

A program has one `main`, with no parameters and no result. Functions can be called before they are defined and can be recursive. Names are unique.

A function with a result type must return on every path. The check looks at structure: a block returns if its last statement is a `return`, or an `if` whose two branches both return. A `while` never counts. A statement after one that always returns is an error.

A call used as a statement may discard its result.

## Contracts

`@deny(...)` before a function lists effects that the function must not have:

```rust
@deny(io, recursion)
fn area(width: i64, height: i64) -> i64 {
    return width * height
}
```

A function has an effect if its own code causes it, or if it calls a function that has it:

| Effect | Cause |
| --- | --- |
| `io` | `print` |
| `arithmetic` | `+`, `-`, `*`, `/`, `%` or a minus sign before anything but a literal, whatever the values |
| `recursion` | A call that can lead back to the function that makes it |

Conditions are not evaluated. A `print` behind `if false` counts, and so does one that no run ever reaches. A function without an effect therefore never has it in any run.

A program in which a function has an effect it denies is rejected. Contracts are checked only when a program has no other errors. If a function on the way to the cause denies the same effect, an implementation may report only that function. A contract does not change what a program does.

`arithmetic` does not cover the trap for too many nested calls. That trap has no effect of its own.

## Evaluation

Operands and arguments are evaluated left to right. `&&` and `||` skip the right operand when the left decides the result.

Arithmetic takes and returns `i64`. Ordering compares `i64`. `==` and `!=` compare two `i64` or two `bool` values. Division truncates toward zero, and the remainder has the sign of the dividend.

These stop the program with a **trap**:

| Condition | Message |
| --- | --- |
| A result outside `i64`, including `-9223372036854775808 / -1` and its remainder | `integer overflow` |
| Division or remainder by zero | `division by zero` |
| A call when too little stack is left | `too many nested calls` |

A trap keeps output already printed, writes `trap: REASON at LINE:COLUMN` to standard error and exits with status 101. Arithmetic traps are the same in every build. How deep calls can nest depends on the system, the C compiler and its settings.

`print` writes a value and a line feed to standard output. If writing fails, the program exits with status 1. Otherwise the program exits with status 0 when `main` returns.

## Memory and undefined behaviour

Values are copied on assignment and when passed to a function. A string copy shares its constant bytes. Nothing in the language allocates heap memory.

Integer, division and control flow behaviour is fully defined, including loops that never finish. Nested calls that use up the stack trap. The check is an estimate, and [Anvil lists the unusual cases](https://github.com/medevilunknown/ANVIL/blob/main/docs/architecture.md#known-gaps) in which a process can still run out of stack and be ended by the operating system.

## Diagnostics

A rejected program produces at least one error, each with a stable code. An implementation may leave out errors that follow from others.

| Code | Meaning |
| --- | --- |
| E0001 | Unexpected character |
| E0002 | Invalid string literal |
| E0003 | Invalid integer literal |
| E0004 | Source is not UTF-8 |
| E0100 | Syntax error |
| E0101 | Nesting limit exceeded |
| E0200 | Unknown binding |
| E0201 | Duplicate binding |
| E0202 | Unknown function |
| E0203 | Duplicate function |
| E0204 | Missing or invalid `main` |
| E0205 | Unknown type |
| E0206 | Unknown or repeated effect in a contract |
| E0300 | Type mismatch |
| E0301 | Wrong number of arguments |
| E0302 | Assignment to an immutable binding |
| E0303 | A path does not return a value |
| E0304 | Unreachable statement |
| E0400 | A function can reach an effect it denies |

## Not in the language yet

Floats, other integer sizes, structures, enumerations, pattern matching, arrays, slices, string operations, closures, generics, traits, modules, imports, visibility, error handling, heap allocation, ownership, borrowing, concurrency, foreign functions, compile-time evaluation, and contracts about memory, waiting or anything else but the three [effects](#contracts) above.

Proposals live in [rfcs](rfcs). An accepted RFC is still not part of the language until it appears above.
