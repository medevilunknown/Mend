# Mend language specification

Version 0.1 draft, 2026-12-31. This describes what the pinned [Anvil](https://github.com/medevilunknown/ANVIL) compiler accepts and does. It can change without notice until a release. [Not in the language yet](#not-in-the-language-yet) lists what is missing.

Every rule here is covered by a program in Anvil's [conformance corpus](https://github.com/medevilunknown/ANVIL/tree/main/tests/conformance).

## Source text

A source file is UTF-8 and ends in `.mend`. Spaces, tabs, carriage returns and line feeds separate tokens and have no other meaning. A comment runs from `//` to the end of the line.

An identifier starts with an ASCII letter or underscore and continues with ASCII letters, digits and underscores. These words are reserved:

```text
fn let mut print if else while return true false struct new move import pub enum match
```

`i64`, `f64`, `u8`, `bool` and `str` are type names where a type is expected. They can also name bindings. `u8(...)`, `f64(...)` and `i64(...)` are conversions of [bytes](#bytes) and [fractions](#fractions), so no function can have these names. The same goes for `sqrt`, the [square root](#fractions). `deny` and the names of effects are special only in a [contract](#contracts), `of` only after the length of an [array](#arrays), and `from` and `as` only in an [import](#modules).

## Grammar

```text
program    = { import } ( foreign | structure | enumeration | function )*
import     = "import" imported { "," imported } "from" ( name | string )
imported   = name [ "as" name ]
foreign    = [ "@" "assume" "(" "no" name { "," "no" name } [ "," ] ")" ] "extern" string signature
structure  = [ "pub" ] "struct" name "{" param { "," param } [ "," ] "}"
enumeration = [ "pub" ] "enum" name "{" case { "," case } [ "," ] "}"
case       = name [ "(" param { "," param } [ "," ] ")" ]
function   = [ "@" "test" ] [ contract ] [ "pub" ] signature block
signature  = "fn" name "(" [ marked { "," marked } [ "," ] ] ")" [ "->" type ]
marked     = [ "mut" | "move" ] param
contract   = "@" "deny" "(" name { "," name } [ "," ] ")"
param      = name ":" type
type       = "i64" | "f64" | "u8" | "bool" | "str" | name | "[" integer "of" type "]" | "[" type "]"
block      = "{" statement* "}"

statement  = "let" [ "mut" ] name [ ":" type ] "=" given
           | name "=" given
           | place "=" given
           | "print" "(" expression ")"
           | call
           | if
           | match
           | "while" expression block
           | "return" [ given ]
given      = expression | "move" ( name | place )
place      = name ( "[" expression "]" | "." name ) { "[" expression "]" | "." name }
if         = "if" expression block [ "else" ( if | block ) ]

match      = "match" expression "{" { name [ "(" name { "," name } [ "," ] ")" ] block } [ "else" block ] "}"
expression = and { "||" and }
and        = compare { "&&" compare }
compare    = sum [ ( "==" | "!=" | "<" | "<=" | ">" | ">=" ) sum ]
sum        = product { ( "+" | "-" ) product }
product    = unary { ( "*" | "/" | "%" ) unary }
unary      = ( "-" | "!" ) unary | postfix
postfix    = primary { "[" expression "]" | "." name }
primary    = integer | fraction | string | "true" | "false" | name | call | made | array | new | "(" expression ")"
array      = "[" expression { "," expression } [ "," ] "]"
           | "[" integer "of" expression "]"
call       = name "(" [ argument { "," argument } [ "," ] ] ")"
argument   = expression | ( "mut" | "move" ) ( name | place )
new        = "new" ( postfix | "[" expression "of" expression "]" )
made       = name [ "." name ] "(" name ":" given { "," name ":" given } [ "," ] ")"
```

There are no semicolons. A statement starts with a keyword or a name, so an expression can continue on the next line. `return` takes a value unless the next token is `}`. Comparisons do not chain: write `a < b && b < c`.

An implementation may limit nesting. Anvil allows 128 levels of blocks, parentheses, brackets and expression depth.

## Types and values

| Type | Values |
| --- | --- |
| `i64` | Signed 64-bit integers |
| `f64` | [Fractions](#fractions) with 64 bits, as in IEEE 754 |
| `u8` | [Bytes](#bytes): whole numbers from 0 to 255 |
| `bool` | `true` and `false` |
| `str` | Immutable UTF-8 text, with its [bytes](#the-bytes-of-a-string) |
| `[N of T]` | [Arrays](#arrays) of `N` values of type `T` |
| `[T]` | An array of `T` of [any length](#arrays-of-any-length), made with [`new`](#memory-and-owners) |
| The name of a structure | [Structures](#structures) with one value for each field |
| The name of an enumeration | One of the cases of the [enumeration](#enumerations) |

There are no implicit conversions. A function without `->` returns nothing, and its call cannot be used as a value.

**Integer literals** are decimal, without leading zeros or separators. `9223372036854775808` is valid only directly after a minus sign.

**Fraction literals** have digits on both sides of a point: `0.5`, `100.0`. A power of ten can follow, as in `1.5e-7` or `2.0E+6`. The part before the point has no leading zeros. The value is the nearest `f64`, and a literal that is too large is an error.

**String literals** use double quotes on one line. Escapes are `\"`, `\\`, `\/`, `\b`, `\f`, `\n`, `\r`, `\t` and `\uXXXX`. Characters above U+FFFF use a surrogate pair. An unpaired surrogate is rejected. A string can contain a zero byte.

### Bytes

A `u8` takes one byte of memory, so it suits files, text and C libraries. Conversions are always written out:

```rust
fn main() {
    let mut block = [4 of u8(0)]
    block[1] = u8(250)
    print(i64(block[1]) + 10)
    print(block[0] < block[1])
}
```

This prints `260` and `true`.

- `u8(n)` makes a byte from an `i64`. It stops the program if the number does not fit, and a literal that does not fit is an error.
- `i64(b)` makes a number from a byte. It always works.
- There is no arithmetic on bytes. Convert to `i64` first.
- Two bytes can be compared. A byte and a number cannot, so write `i64(b) == 10` or `b == u8(10)`.

### The bytes of a string

`text.bytes` is the UTF-8 encoding of a `str`, as an [array of any length](#arrays-of-any-length) with the type `[u8]`:

```rust
fn count(text: str, wanted: u8) -> i64 {
    let mut found = 0
    let mut i = 0
    while i < text.bytes.len {
        if text.bytes[i] == wanted { found = found + 1 }
        i = i + 1
    }
    return found
}

fn main() {
    print(count("banana", u8(97)))
    print("é".bytes.len)
    let mut own = new "new".bytes
    own[0] = u8(78)
    print(own[0])
}
```

This prints `3`, `2` and `78`.

- `text.bytes.len` counts bytes, not characters. The `é` above has two.
- Nothing is copied. A function with a parameter `[u8]`, also one in C, can look at the bytes. There is no promise of a zero after the last one.
- The bytes cannot change. Assigning to them, lending them with `mut` and giving them away with `move` are errors. `new text.bytes` makes a copy that can change.
- A `str` is not a `[u8]`, so `.bytes` has to be written. There is no other field: `text.len` and `text[0]` are errors, because it would not be clear whether they mean bytes or characters.

### Fractions

An `f64` is what C calls `double`. It has about 16 digits:

```rust
fn main() {
    let price = 2.5
    let count = 3
    print(price * f64(count))
    print(i64(price))
    print(0.1 + 0.2)
}
```

This prints `7.5`, `2` and `0.30000000000000004`.

- `f64(n)` makes a fraction from an `i64`. It rounds to the nearest one, and halfway to the one whose last bit is 0. Up to 9007199254740992 nothing is lost.
- `i64(x)` cuts off everything after the point, so `i64(-2.9)` is `-2`. It stops the program if the result does not fit, and also for `nan`.
- `sqrt(x)` is the fraction closest to the exact square root of a fraction. It is `nan` for a negative number, and `sqrt(-0.0)` is `-0.0`. It never stops the program.
- `+`, `-`, `*`, `/` and `-x` work on fractions. A fraction and a whole number cannot be mixed, so write `x * 2.0`. There is no `%`.
- Each step is rounded on its own, to the nearest `f64`. An implementation must not combine steps or use more digits in between, so the result is the same on every computer.
- Arithmetic on fractions never stops the program. A result that is too large is `inf` or `-inf`, and so is a number divided by zero. `0.0 / 0.0` is `nan`.
- `nan` is not equal to anything, itself included, and `<`, `<=`, `>` and `>=` are false for it. `0.0` and `-0.0` are equal.
- `print` rounds to the fewest digits that give the same number when read back. It uses a power of ten below 0.00001 and from 10000000000000000: `1.5e-07`, `1.0e+16`.

## Arrays

An array holds a fixed number of values of one type, which can be an array or a [structure](#structures). The length is part of the type. It is a literal from 1 to 16777216.

```rust
let mut steps = [4200, 8100, 6400]
let seen: [100 of bool] = [100 of false]
steps[0] = steps[1] + 1
print(steps.len)
```

`[a, b, c]` lists the elements, at least one and all of the same type. `[100 of value]` evaluates `value` once and makes that many copies. `a[i]` is an element. The first has index 0. `a[i] = value` changes one and needs `let mut`. `a.len` is the length, an `i64`.

An index below 0 or not below the length stops the program. If the index is a literal, the program is rejected.

An array is a value like any other. After `let b = a`, a change to `b` does not affect `a`. A parameter without `mut` cannot be changed, so an implementation can pass an array to a function without copying it. A function can change an array that is [lent](#lending) to it. `==`, `!=` and `print` do not take arrays.

### Arrays of any length

A parameter can leave the length open. It then accepts every array with elements of that type:

```rust
fn sum(a: [i64]) -> i64 {
    let mut total = 0
    let mut i = 0
    while i < a.len {
        total = total + a[i]
        i = i + 1
    }
    return total
}

fn main() {
    print(sum([1, 2, 3]))
    print(sum([100 of 2]))
}
```

This prints `6` and `200`. In the function, `a.len` is the length of the array that was passed. Elements can be read, and changed if the parameter has `mut`. The parameter can be passed on to another `[T]`, but not to a parameter with a fixed length.

The array still belongs to the caller, so the function can look at it only during the call. It cannot return the parameter, give it a second name or replace the whole array. `new a` makes a copy that it can keep. A literal index below 0 is rejected. Any other wrong index stops the program.

### Memory and owners

`new` makes an array whose length can be chosen while the program runs. Its type is `[T]`, also for variables and results:

```rust
fn squares(n: i64) -> [i64] {
    let mut a = new [n of 0]
    let mut i = 0
    while i < n {
        a[i] = i * i
        i = i + 1
    }
    return a
}

fn last(move a: [i64]) -> i64 {
    return a[a.len - 1]
}

fn main() {
    let mut a = squares(5)
    let b = new a
    a = new [3 of 7]
    print(b[4] + a.len)
    print(last(move a))
}
```

This prints `19` and `7`.

- `new [n of x]` has `n` elements, and `n` can be any `i64` expression. Zero is allowed. A negative length stops the program, and so does a lack of memory.
- `new [1, 2, 3]` has the listed elements. `new a` copies the elements of any array.

Elements can be of every type that has a fixed size. An array of any length can be a [field](#structures-that-own-arrays), but not an element of another array yet.

**One owner.** The variable owns its array. `let b = a` is therefore an error for such an array: `new a` makes a copy, and `move a` gives the array away. After `move a`, the name `a` cannot be used, unless it is `let mut` and gets another array first. `move` stands before the value of a binding, of an assignment, of a field or of a `return`, or before an argument. `return a` gives `a` to the caller without the word.

**Parameters.** `fn last(move a: [i64])` takes the array for good. It is called as `last(move a)`, or with an array that has no name yet, as in `last(new [1, 2])`. Every other parameter only looks at the array, or changes its elements with [`mut`](#lending).

**When it is freed.** Nothing has to be freed by hand, and there is no garbage collector. An array is freed

- at the end of the block of its owner, or at a `return` that leaves the block,
- when its owner gets another array, after that one is finished,
- after the statement or condition that made it, if it never had a name,
- at the end of the other branch, if one branch of an `if` gives it away. It cannot be used after the `if`.

**What cannot be given away:** a parameter without `move`, an element of an array, a variable from outside a loop that does not get another array before the next round, and a variable after `&&` or `||`, because that part does not always run. `a[i] = f(move a)` is rejected too, because the place is found before `f` is called.

### Structures that own arrays

A field can have the type `[T]`. Then the structure owns the array:

```rust
struct Text { bytes: [u8], used: i64 }

fn add(mut text: Text, byte: u8) {
    if text.used == text.bytes.len {
        let mut more = new [2 * text.used + 4 of u8(0)]
        let mut i = 0
        while i < text.used {
            more[i] = text.bytes[i]
            i = i + 1
        }
        text.bytes = move more
    }
    text.bytes[text.used] = byte
    text.used = text.used + 1
}

fn main() {
    let mut text = Text(bytes: new [0 of u8(0)], used: 0)
    let mut i = 0
    while i < 100 {
        add(mut text, u8(i))
        i = i + 1
    }
    print(text.used)
    print(text.bytes[99])
}
```

This prints `100` and `99`. Everything said above about the owner of an array holds for such a structure, and for one that contains it:

- It is given away with `move text`, returned and freed as a whole. `let b = text` is an error, and so is `new text`. A copy is built by hand, as in `Text(bytes: new text.bytes, used: text.used)`.
- A field gets another array with `text.bytes = move more` or `text.bytes = new more`. The old array is freed after the new value is finished. The structure is never without one.
- `move text.bytes` is an error, because the rest would be left without its array.
- A function with a parameter `mut text: Text` can replace the arrays in it, and the whole structure. That is different from a parameter `mut bytes: [u8]`, where only the elements can change.
- `text.bytes[i] = f(mut text)` and `text.bytes[f(mut text)]` are errors. The place is found first, and `f` could free it. `text.used = f(mut text)` is allowed.

A structure owns at most 256 arrays and [files](#standard-input-and-output), those of the structures inside it included. An array cannot have elements that own an array.

## Structures

A structure is a type made of named fields:

```rust
struct Point { x: i64, y: i64 }
struct Robot { name: str, at: Point, seen: [8 of Point] }

fn main() {
    let home = Point(x: 0, y: 0)
    let mut robot = Robot(name: "Bo", at: home, seen: [8 of home])
    robot.at.x = 3
    robot.seen[1] = robot.at
    print(robot.seen[1].x + home.x)
}
```

This prints `3`. A structure has at least one field, and its field names are all different. It can be used before it is declared. Structures, functions and [enumerations](#enumerations) cannot share a name, and a structure cannot be called `i64`, `f64`, `u8`, `bool`, `str` or `unit`. It cannot contain itself, directly or through other structures and arrays.

`Point(x: 1, y: 2)` makes a value. It gives every field once, by name, in any order. `p.x` is a field, and `p.x = value` changes it if `p` is `let mut`. Fields and elements can be combined, as in `robot.seen[1].x = 5`.

Structures are values like arrays: `let b = a` makes `b` independent, a function can change only what is [lent](#lending) to it, and `==`, `!=` and `print` do not take them.

A type can take up at most 268435456 bytes and can be nested 128 levels deep. For this count an `i64` or `f64` takes 8 bytes, a `u8` or `bool` 1, and a `str` or a field for an array of any length 16. Fields lie in the order written, aligned as in C.

## Enumerations

An enumeration is a type whose values are one of a few named cases:

```rust
enum Light { red, green, yellow }

fn next(light: Light) -> Light {
    match light {
        red { return Light.green }
        green { return Light.yellow }
        yellow { return Light.red }
    }
}

fn main() {
    let mut light = Light.red
    light = next(light)
    print(light == Light.green)
}
```

This prints `true`. `Light.red` is a value, written with its type. In a `match`, a case is written without it.

- **`match` runs the block of the case that the value has.** Every case is there once, in any order. `else { }` at the end stands for all that are left, and there has to be at least one. If every block returns, nothing has to follow the `match`. It gives no value.
- **`==` and `!=` compare two values of the same enumeration.** There is no order, so `<` is an error.
- **No number is behind a case.** `i64(Light.red)` and `light = 1` are errors, and `print` does not take one. [`expect`](#tests) says only that the comparison failed.
- **They are values.** Structures and arrays can have them, functions can take, return and [lend](#lending) them. They cannot be passed to C. A [test](#tests) cannot have a parameter with one yet.

An enumeration has 1 to 256 cases with different names, and a value takes 1 byte. It can be used before it is declared. Its name follows the same rules as that of a structure. If a variable has the same name as an enumeration, `name.part` means the variable.

### Cases with fields

A case can have fields, which only a value of that case has:

```rust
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
    match find([10, 20, 30], 25) {
        at(place) { print(place) }
        nothing { print("not there") }
    }
}
```

This prints `not there`. `Found.at(place: i)` gives every field of the case once, by name, in any order, as for a [structure](#structures).

- **A `match` lists all fields of the case,** by their names, in any order. In the block they are bindings that cannot change. The names follow the [rules for bindings](#bindings), so none of them can repeat one that is visible. A field cannot get another name.
- **The block has copies,** made before it runs. Changing the variable that was matched does not change them. A copied array or structure counts for [`@deny(copy)`](#contracts).
- **There is no other way to a field.** `found.place` is an error.
- **`==` and `!=` do not work** if any case of the enumeration has fields.
- **A field can have any type,** also [one that owns an array](#cases-that-own-arrays). An enumeration cannot contain itself.

A value takes 1 byte for the case and room for the fields. Two cases use the same room for fields of the same type. Fields of different types have room of their own, also if they are in different cases. So `Found` takes 16 bytes in C, and `enum A { a(x: i64), b(y: f64) }` takes 24.

### Cases that own arrays

A field of a case can be an array of any length, a `File`, or a structure or enumeration that owns one. Then the value [owns](#memory-and-owners) it, and is given away and freed as a whole, like a [structure that owns arrays](#structures-that-own-arrays).

```rust
enum Line { text(bytes: [u8]), end }

fn length(line: Line) -> i64 {
    match line {
        text(bytes) { return bytes.len }
        end { return 0 }
    }
}

fn bytes_of(move line: Line) -> [u8] {
    match move line {
        text(bytes) { return bytes }
        end { return new [0 of u8(0)] }
    }
}

fn main() {
    let line = Line.text(bytes: new "hello".bytes)
    print(length(line))
    print(bytes_of(move line).len)
}
```

This prints `5` twice. The array is made once and never copied.

- **`match line` only looks.** In the block, `bytes` is the array in `line`. It cannot be changed or given away, and `new bytes` makes a copy. While such a block runs, the variable cannot be assigned, lent with `mut` or given away, not even another part of it. In `match h.line`, this is true for all of `h`. Blocks that get nothing that owns an array can change the variable.
- **`match move line` gives the arrays to the block.** The block can keep one, or pass it on with `move`. What is left is freed at the end of the block. A block for a case without arrays, and an `else`, free the value before they start. `line` was [given away](#memory-and-owners) then. If it was declared with `let mut`, it can get a new value, also in the block.
- **Only a whole variable can stand after `match move`,** as after every `move`. To take the arrays from the result of a call, put it in a variable first. A `match` on the call itself only looks, and the value is freed after the `match`.
- **Other fields are copied** in both forms.
- **An array inside a case cannot be changed in place.** Take it with `match move`, change it and make a new value.
- **The end of such a value counts as `free`** for [`@deny(free)`](#contracts), also if its case has no array.

Each array place of a value takes 16 bytes. Those that its case does not use hold an array without elements, which needs no other memory.

## Bindings

`let` creates a binding that cannot change. `let mut` creates one that can be assigned a value of the same type. Parameters cannot be assigned, except those marked [`mut`](#lending). Every binding has an initial value.

```rust
let limit = 10
let mut total: i64 = 0
total = total + limit
```

A binding is visible from the end of its `let` to the end of its block. A name cannot repeat one that is already visible. Sibling blocks can reuse a name. Functions have separate names from bindings.

## Functions

A program has one `main`, which returns nothing and can take the [arguments](#arguments-and-exit-status) of the program. Functions can be called before they are defined and can be recursive. In one [file](#modules), no two functions, structures or enumerations have the same name.

A function with a result type must return on every path. The check looks at structure: a block returns if its last statement is a `return`, or an `if` whose two branches both return. A `while` never counts. A statement after one that always returns is an error.

A call used as a statement may discard its result.

## Lending

A parameter marked `mut` lets the function change a variable of its caller. The caller writes `mut` as well:

```rust
fn swap(mut a: [6 of i64], i: i64, k: i64) {
    let old = a[i]
    a[i] = a[k]
    a[k] = old
}

fn main() {
    let mut numbers = [5, 3, 9, -1, 3, 0]
    swap(mut numbers, 0, 5)
    print(numbers[0])
}
```

This prints `0`. Only arrays and structures can be lent. The argument is a `let mut` variable, a `mut` parameter, or an element or field of one, as in `f(mut game.players[2])`. Its type must match exactly, except that a parameter `[T]` takes every length. The function can do everything with it that is possible with a `let mut` variable, including lending it to another call. The loan ends when the call returns.

If a call lends a variable or gives it away with [`move`](#memory-and-owners), no other argument of that call may lend it, or pass it or a part of it as an array or a structure. This includes calls inside the other arguments. `f(mut rows[0], rows[1])` is rejected, although the parts differ. A number, `bool` or `str` read from the variable is allowed.

Arguments are still evaluated from left to right. A number that was read before a change keeps its value: `a[0] + bump(mut a)` uses the old `a[0]`.

Lending has no effect of its own in a [contract](#contracts).

## Modules

A program can have several files. Each one lists the functions, structures and enumerations that it takes from others:

```rust
import read_row, Row as Line from "lib/rows.mend"

fn show(line: Line) {
    print(line.amount)
}

fn main() {
    show(read_row(3))
}
```

`lib/rows.mend` marks what others may use with `pub`:

```rust
pub struct Row { amount: i64 }

pub fn read_row(n: i64) -> Row {
    return Row(amount: twice(n))
}

fn twice(n: i64) -> i64 {
    return 2 * n
}
```

- Imports stand before everything else in a file. An imported name is used like one that the file declares. `as` gives it another name in this file, and is needed if the name is already used there. An import that nothing uses is allowed.
- The path is in quotes and ends in `.mend`. It starts at the folder of the file given to the compiler, in every file of the program, uses `/` and has no `..`. Upper and lower case count, also on systems that ignore them.
- Without `pub`, a function, structure or enumeration is private to its file. The fields of a public structure are visible wherever a value of it is, and the cases of a public enumeration wherever it is imported. A public function or structure cannot mention a private structure or enumeration of its file. C functions are always private, so a `pub fn` has to call them for others.
- An import is not passed on: another file cannot take from this one what this one imported.
- A file is read once, however many files import it. Files cannot import each other in a circle.
- `main` belongs to the file given to the compiler, and no other file has a function with that name.

Two files can use one name for different things. All files are compiled together as one program, so [contracts](#contracts) hold across files. A function that nobody calls has to be correct too, but an implementation can leave it out of the program. In a function with a contract, `pub` follows the contract: `@deny(io) pub fn`.

A name without quotes is a file of the [library](../lib) that comes with the compiler:

```rust
import exp, sum from numbers

fn main() {
    print(sum([exp(0.5), exp(1.5)]))
}
```

This is `lib/numbers.mend`, next to the folder of the compiler. `--library FOLDER` names another folder. A program can have its own `numbers.mend` as well, because that one needs quotes. A file of the library can import only from the library. A trap in it stops with `at numbers:12:5`.

### Packages

If the library has no file with the name, it means a package: a folder with Mend files in the folder `packages`, next to the file given to the compiler. Nothing is downloaded.

```text
main.mend
packages/csv/csv.mend     what "from csv" means
packages/csv/bytes.mend
```

- `import cells from csv` reads `packages/csv/csv.mend`. The other files of the package cannot be imported from outside, and a path in quotes cannot start with `packages/`.
- Paths in quotes inside a package start at the folder of the package. So a folder that was copied there works without a change to it.
- A package can import the library and other packages, by name. Those are in the same `packages`. A package inside a package is not found.
- If the library and `packages` both have a name, importing it is an error. Files of the library never import a package.
- A package cannot declare [C functions](#calling-c), and has no `main`.
- A file of a package can also be the one given to the compiler, to check it alone. The packages it imports are then those around it, unless it has a folder `packages` of its own.

Messages and traps name the file from the folder of the program, as in `at packages/csv/bytes.mend:3:5`. This describes the compiler. The command copies packages, so that nobody has to do it by hand:

```sh
mendlang add csv ../shared/csv
```

It is started in the folder of the program. It copies the `.mend` files of the folder and of those inside it, and a licence or README at the top, but not hidden files or a folder `packages`. It writes to `packages.json` where the copy came from, a checksum, and the [effects](#contracts) of every public function. Both belong in the repository of the program. Nothing in a package runs.

The same command later is an update. It changes nothing and says why if

- a function can do more than before. An added `print` changes no type, so the program would build as if nothing had happened:

  ```text
  rows: 1 function can do more than before
    cells: io, in rows.mend:6: print(n)
  Nothing was changed. To accept this: mendlang add --accept rows ../shared/rows
  ```

- a public function or structure is gone or has another type
- another package in the program does more because of it, or does not build with it
- somebody changed the copy

`mendlang packages` compares every copy with the record, for example in the tests of a program, and ends with status 1 if something differs. Effects say what code can do, not that it is right, and the checksum does not say who wrote it.

### From a Git repository

Instead of a folder, `mendlang add` takes the address of a Git repository. `--folder` says where in it the package is, if it is not all of it:

```sh
mendlang add --folder shared/csv csv https://github.com/medevilunknown/Mend
```

- It takes the newest commit of the main branch, or what `--at` names: a tag, a branch, or a commit with all of its digits. `packages.json` records the address, the folder and the full commit. A tag can be moved later, a commit cannot.
- The same command later is an update, with the same comparison. The command that it prints for accepting names the commit that it compared, so nothing newer gets in between.
- Addresses start with `https://` or `ssh://`, or look like `git@host:path`. One with a password in it is refused, because the record would show it to others. For a private repository, Git asks its own credential helper.
- Only this command uses the network. Building, testing and `mendlang packages` do not.

It needs the program `git`. The repository is not checked out: one commit is fetched to a temporary folder, and only the files of the package are read from it. So hooks, filters and submodules of the repository never run. A link among the files is an error, and so is a name that an import cannot write, or two names that differ only in upper and lower case.

## Arguments and exit status

`main` can have one parameter, an array of strings. It holds what was typed after the name of the program, in that order and without the name:

```rust
import stop from system

fn main(arguments: [str]) {
    if arguments.len == 0 {
        print("give at least one name")
        stop(u8(1))
    }
    print(arguments[0])
}
```

- The parameter can have any name. Its type is `[str]`, without `mut` or `move`. A program whose `main` has no parameter ignores all arguments.
- A `str` is always UTF-8. If an argument is not, the program writes that to standard error and exits with status 1 before `main` starts.
- With the `mendlang` command, the arguments follow the file, as in `mendlang run hello.mend Asha "Rao Vikram"`. With `anvil`, they follow `--`.

`system` is a module of the compiler and not a file. `import ... from system` never reads one, also if the library has a `system.mend`. It has the functions `stop` and [`expect`](#tests), and what is needed for [standard input and output](#standard-input-and-output) and for [files](#files). `stop` takes a `u8` and ends the program with it as the exit status, after everything that was printed. If the output cannot be written, the status is 1. Like a trap, it frees nothing. The compiler does not use that `stop` never returns: a function with a result still needs a `return` on every path.

### Standard input and output

`print` writes one value and a line feed. To read, or to write bytes as they are, a program imports from `system`:

```rust
import input, output, read, write from system

fn main() {
    let mut from = input()
    let mut to = output()
    let mut block = [65536 of u8(0)]
    let mut size = read(mut from, mut block, 0)
    while size > 0 {
        write(mut to, block, 0, size)
        size = read(mut from, mut block, 0)
    }
}
```

This copies everything from standard input to standard output.

| Name | Meaning |
| --- | --- |
| `File` | The type of a file. It has no fields, and cannot be compared or printed |
| `input()`, `output()`, `errors()` | Standard input, standard output and standard error, each a `File` |
| `read(mut file, mut bytes, from)` | Reads into an array of `u8`, starting at the index `from`. The result is how many bytes came. It is 0 only at the end of the input, and can be less than there is room for |
| `write(mut file, bytes, from, to)` | Writes the bytes from the index `from` up to, but not including, `to` |

- **Ranges.** `read` needs an index inside the array, so there is always room for a byte. `write` needs `0 <= from <= to <= bytes.len`. Anything else is a [trap](#evaluation) before a byte is read or written.
- **Direction.** Writing to standard input is a trap, and so is reading from the other two.
- **Order.** Before `write` sends anything to standard output, it sends what `print` has collected. `write` itself keeps nothing back.
- **Failures.** If the system cannot read or write, the program writes the reason and the position to standard error and exits with status 1, as in `cannot read: Is a directory at 7:20`. The reason is in the words of the system.
- **Owners.** A `File` has one [owner](#memory-and-owners), like an array made with `new`. `let b = a` is an error, and `move a` gives it away. A structure can have a `File` as a field and then owns it. An array cannot have one as an element, and C cannot get one. Standard input, output and error stay open when their owner ends.

### Files

`open` opens a file for reading and `create` one for writing. `create` makes the file if it does not exist, and empties it if it does:

```rust
import create, is_open, open, problem, read, stop, write from system

fn main(arguments: [str]) {
    if arguments.len != 2 {
        print("give the name of a file and one for the copy")
        stop(u8(1))
    }
    let mut from = open(arguments[0].bytes)
    if !is_open(from) {
        print(problem(from))
        stop(u8(1))
    }
    let mut to = create(arguments[1].bytes)
    if !is_open(to) {
        print(problem(to))
        stop(u8(1))
    }
    let mut block = [65536 of u8(0)]
    let mut size = read(mut from, mut block, 0)
    while size > 0 {
        write(mut to, block, 0, size)
        size = read(mut from, mut block, 0)
    }
}
```

| Name | Meaning |
| --- | --- |
| `open(path)`, `create(path)` | Both take the path as an array of `u8` and always give a `File` |
| `is_open(file)` | Whether that worked. It is `true` for standard input, output and error |
| `problem(file)` | A `str` that says why not, or an empty one if the file is open |

- **Reasons.** `problem` gives one of these: `does not exist`, `is a folder`, `not allowed`, `too many open files`, `is not a possible name` or `cannot be opened`. They are the same on every system. A path is not possible if it is too long or has a byte 0 in it.
- **Paths.** All of the array is the path. One that does not start with `/` begins at the folder in which the program was started. It can contain any byte but 0.
- **A file that is not open.** Reading or writing one is a [trap](#evaluation), so a program that does not ask never mistakes it for an empty file. Reading a file from `create` is a trap too, and so is writing one from `open`.
- **Closing.** A file is closed when its [owner](#memory-and-owners) ends or gets another file. To close one earlier, give it to a function with `move`. If the system says only then that writing failed, the program writes `cannot write: ` and the reason to standard error and exits with status 1. After `stop` or a trap the system closes all files, and such a failure goes unnoticed.
- **Effects.** `is_open` and `problem` have none. Everything else about files has [`io`](#contracts), and nothing has `alloc`.

An implementation may not allow files at all. In the playground, `open` and `create` fail with `not allowed`.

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
| `io` | `print`, [`stop`](#arguments-and-exit-status), `input`, `output`, `errors`, `open`, `create`, `read`, `write`, or the end of the owner of a [file](#standard-input-and-output) |
| `arithmetic` | `+`, `-`, `*`, `/`, `%` or a minus sign before anything but a literal, whatever the values. Not on [fractions](#fractions) |
| `recursion` | A call that can lead back to the function that makes it |
| `copy` | Copying an array or a structure that exists already, see below |
| `alloc` | `new`, also if the array has no elements or the C compiler removes it later |
| `free` | Freeing an array, because [its owner](#memory-and-owners) ends or gets another one |

Conditions are not evaluated. A `print` behind `if false` counts, and so does one that no run ever reaches. A function without an effect therefore never has it in any run.

A program in which a function has an effect it denies is rejected. Contracts are checked only when a program has no other errors. If a function on the way to the cause denies the same effect, an implementation may report only that function. A contract does not change what a program does.

These have the effect `copy`, if the value is an array or a structure:

- Using a name, an element or a field as the value of a binding, an assignment, an element, a field or a `return`: `let b = a`, `[a, a]`, `Pair(first: a, second: b)`
- Filling an array with one: `[8 of a]`
- Copying an array of any length with `new a`, also if its elements are numbers
- Assigning a new value that reads or lends the variable it is assigned to: `a = f(a)`, `a = f(mut a)`, `a[0] = f(a[1])`. The new value is finished before the old one is replaced

Making a value, passing or lending one to a function and reading a number, `bool` or `str` from one are not copies. A copy counts even if the C compiler removes it later. The error says how many bytes are copied, if that is known before the program runs.

`alloc` is about the heap. Only `new` has it: `print`, arrays with a fixed length, structures and calls take no memory from it. What the system allocates before `main` does not count. `free` belongs to the function in which the owner ends, so a function that takes an array with `move` and keeps it has the effect, and one that returns the array does not. The error names the owner, such as `text` or `text.bytes`:

```rust
@deny(alloc)
fn last(move a: [i64]) -> i64 {
    return a[a.len - 1]
}
```

This is accepted. With `@deny(alloc, free)` it is rejected, because `last` frees `a`. An implementation may do the work of a caller a little earlier or later, as long as the program behaves the same.

`arithmetic` does not cover the traps for an index out of range, a number that does not fit in `u8` or `i64` when it is converted, a failed [`expect`](#tests), too many nested calls and arrays or structures that do not fit. These traps have no effect of their own.

## Tests

`@test` before a function makes it a test. It can stand in any file and use the private functions there:

```rust
import expect from system

fn largest(values: [i64]) -> i64 {
    let mut best = values[0]
    let mut i = 1
    while i < values.len {
        if values[i] > best { best = values[i] }
        i = i + 1
    }
    return best
}

@test
fn finds_the_largest() {
    expect(largest([1, 5, 3]) == 5)
    expect(largest([-1]) == -1)
}
```

`mendlang test rows.mend` runs the tests in the file and in every file that it imports by path, directly or not. Tests in the library or in a [package](#packages) run only if a file of it is named. No `main` is needed, and it does not run.

- **`expect`** takes a `bool`. If it is `false`, the program stops with a [trap](#evaluation). If the argument is a comparison, the message has both values as `print` shows them, as in `trap: expected 0 == -1 at 14:5`. Both sides are evaluated once. `expect` works in every function, not only in tests, and is never left out. It has none of the [effects](#contracts).
- **What a test looks like.** It has no result and no `pub`, and is not `main`. A contract comes after `@test`, as in `@test @deny(alloc) fn`. `test` is not a reserved word.
- **Parameters.** A test can have them, and then `mendlang test` [chooses the values](#tests-that-search-for-a-mistake). They have no `mut` or `move`, and no `File` in them.
- **Calls.** Only a test can call a test, and no other file can import one.
- **Passing.** A test passes if it returns. It fails if it traps, calls [`stop`](#arguments-and-exit-status), ends in another way or takes longer than ten seconds. `--seconds` changes that limit.
- **Running.** Each test is a process of its own with empty standard input, in the current folder. One that fails does not stop the others. What a test writes is shown only if it fails.
- **Exit status.** 0 if every test passed. 1 if one failed, if a file has none, or if a program was rejected.

Tests are checked like all other code, also by `check`, `run` and `build`, but they are not part of the program.

### Tests that search for a mistake

A test with parameters says what has to be true for all values:

```rust
import expect from system

fn largest(values: [i64]) -> i64 {
    let mut best = 0
    let mut i = 0
    while i < values.len {
        if values[i] > best { best = values[i] }
        i = i + 1
    }
    return best
}

@test
fn none_is_larger_or_missing(values: [i64]) {
    if values.len == 0 { return }
    let best = largest(values)
    let mut found = false
    let mut i = 0
    while i < values.len {
        expect(values[i] <= best)
        if values[i] == best { found = true }
        i = i + 1
    }
    expect(found)
}
```

`largest` is wrong if all numbers are negative. `mendlang test` finds that and writes a test for it:

```text
rows.mend  none_is_larger_or_missing  failed
    trap: expectation failed at 24:5

    the smallest case found, from seed 1:

    @test
    fn none_is_larger_or_missing_again() {
        none_is_larger_or_missing([-1])
    }

0 passed, 1 failed
```

- **Values.** They are chosen from the types: numbers, `bool`, `str`, structures, and arrays of these. Small values and those at the edges come more often, such as the smallest `i64`, infinity, `nan`, an empty text and an empty array.
- **Runs.** 1,000, or as many as `--runs` says. The time limit is for all of them together. If it ends them early, the test passes and the report says how many there were. A single run that does not finish is a failure.
- **Seed.** The values depend on the seed, the name of the test and the number of the run, and are the same on every computer. The seed is 1 unless `--seed` gives another.
- **A smaller case.** After a failure, `mendlang test` tries simpler values as long as the test still fails, with any message. The result is the smallest case found, which need not be the smallest there is.
- **What it means.** A test that passes has found no mistake in that many runs. It has not proven that there is none.

## Calling C

`extern` declares a C function. The text names the header that has it:

```rust
extern "stdlib.h" fn labs(n: i64) -> i64

fn main() {
    print(labs(3 - 10))
}
```

This prints `7`. The function is then called like any other, and its name must differ from all other functions and structures in the file. It is private to that file. The header is a relative path without `..`, from the folder of the file given to the compiler. Parameters are `i64`, `f64`, `u8`, `bool` or arrays of numbers, and results are `i64`, `f64`, `u8` or `bool`. `main` cannot be a C function.

A program is rejected when it is built if the header does not have the function, or if the types do not fit:

- The numbers of arguments must be the same. A header that leaves them open, as in `int f();`, is rejected.
- An argument must be converted to the type in the header without losing anything. An `i64` fits a signed 64-bit integer, an `f64` fits `double`, a `u8` fits `uint8_t` and every larger integer type, and a `bool` fits a C `bool` and every integer type.
- A result for `i64` can have any integer type with values that all fit, or a C `bool`. A result for `f64` can be `double`, `float`, an integer type with at most 32 bits or a C `bool`. A result for `u8` can be `uint8_t` or a C `bool`. A result for `bool` must be a C `bool`.
- An array of `i64` fits `const int64_t *`, and with `mut` it fits `int64_t *`. An array of `u8` fits `const uint8_t *` or `uint8_t *` in the same way, and an array of `f64` fits `const double *` or `double *`. An array of `u8` does not fit `char *`.

C gets the address of the first element, without a copy. As with functions in Mend, `mut` stands before the name in the declaration and before the argument in the call:

```rust
extern "input.h" fn read_input(mut bytes: [4096 of u8], room: i64) -> i64
```

The declaration can leave the length open, as in `mut bytes: [u8]`. The length is not passed along, so give it to the function if it needs it. Nothing checks that C stays inside the array, or that it forgets the address after the call.

This compares the program with the header. It cannot tell whether the library was built from the same one, and it does not check the types of extra arguments for a function with `...`.

A C function can do anything, so the rules for [traps](#evaluation), [memory](#memory-and-undefined-behaviour) and the stack do not cover it. An implementation may refuse to run C functions. The interpreter of Anvil and the playground do.

Nobody knows what effects a C function has. `@assume` says what the program relies on:

```rust
@assume(no io, no recursion)
extern "stdlib.h" fn labs(n: i64) -> i64
```

If a function denies an effect and can reach a C function without a claim about that effect, the program is rejected. With a claim from each of them it is accepted, and the contract is *trusted*. It is *verified* only if no C function can be reached. `@assume` is not allowed before a function in Mend, and `@deny` is not allowed before a C function.

An implementation can offer a build that tests claims. Anvil does with `--test-claims`: the program stops when a C function with `@assume(no io)` writes to standard output or standard error, or one with `@assume(no alloc)` asks the C library for memory, and a report lists what was tested. That can show that a claim is false, but not that it is true, so the contract stays trusted.

## Evaluation

Operands and arguments are evaluated left to right. `&&` and `||` skip the right operand when the left decides the result. The fields of a new structure are evaluated in the order written. In `a[i].x = value`, the place comes first, from left to right and with its index checks, then the value.

Arithmetic takes and returns `i64`, or [`f64`](#fractions). Ordering compares two values of the same number type. `==` and `!=` also compare two `bool` values, or two values of one [enumeration](#enumerations). Division of whole numbers truncates toward zero, and the remainder has the sign of the dividend.

These stop the program with a **trap**:

| Condition | Message |
| --- | --- |
| A result outside `i64`, including `-9223372036854775808 / -1` and its remainder | `integer overflow` |
| Division or remainder by zero | `division by zero` |
| An index outside an array | `index out of range` |
| `read` from or `write` to a [file](#standard-input-and-output) with a range outside the array | `index out of range` |
| `read` from or `write` to a [file](#files) that could not be opened | `file is not open` |
| `read` from a file for writing | `file is not open for reading` |
| `write` to a file for reading | `file is not open for writing` |
| `expect` with a comparison that is `false` | `expected LEFT == RIGHT`, with the values and the operator |
| `expect` with a comparison of [cases](#enumerations) that is `false`, or with anything else that is `false` | `expectation failed` |
| `new [n of x]` with `n` below 0 | `negative array length` |
| `new` when the system refuses the memory | `not enough memory` |
| `u8(n)` with a number below 0 or above 255 | `number does not fit in u8` |
| `i64(x)` with a fraction that is too large or small, or `nan` | `number does not fit in i64` |
| A call when too little stack is left | `too many nested calls` |
| A call, or the start of `main`, when too little stack is left for the arrays and structures | `arrays do not fit on the stack` |

A trap keeps output already printed, writes `trap: REASON at LINE:COLUMN` to standard error and exits with status 101. In an [imported file](#modules) the position starts with its path, as in `at lib/rows.mend:3:5`. Arithmetic, index and conversion traps are the same in every build. How deep calls can nest and how large arrays and structures can be depends on the system, the C compiler and its settings.

`print` writes a value and a line feed to standard output. If writing fails, the program exits with status 1. Otherwise the program exits with status 0 when `main` returns, or with the status given to [`stop`](#arguments-and-exit-status).

An implementation can leave out an array that nothing uses. Then the program does not stop for a lack of memory there. Linux can also promise memory that it does not have, and end the program when the memory is used.

## Memory and undefined behaviour

During a call, a [lent](#lending) variable has a second name in the function, and nothing else in that call can refer to it. Otherwise two names never share a value that can change. Assigning an array with a fixed length or a structure to a name copies it. A string copy shares its constant bytes. Arrays with a fixed length and structures live on the stack. Only `new` allocates heap memory. Each such array has [one owner](#memory-and-owners), is freed once and cannot be used afterwards. A trap ends the program without freeing anything, and the system takes the memory back.

Integer, division, index and control flow behaviour is fully defined, including loops that never finish. Nested calls that use up the stack trap. The check is an estimate, and [Anvil lists the unusual cases](https://github.com/medevilunknown/ANVIL/blob/main/docs/architecture.md#known-gaps) in which a process can still run out of stack and be ended by the operating system.

## Diagnostics

A rejected program produces at least one error, each with a stable code. An implementation may leave out errors that follow from others.

| Code | Meaning |
| --- | --- |
| E0001 | Unexpected character |
| E0002 | Invalid string literal |
| E0003 | Invalid number literal |
| E0004 | Source is not UTF-8 |
| E0100 | Syntax error |
| E0101 | Nesting limit exceeded |
| E0200 | Unknown binding |
| E0201 | Duplicate binding, field or case |
| E0202 | Unknown function or structure |
| E0203 | Duplicate function, structure or enumeration, an imported name that is already used, or a name that belongs to a built-in type or function |
| E0204 | Missing or invalid `main`, or one in an imported file |
| E0205 | Unknown type |
| E0206 | Unknown or repeated effect in `@deny` or `@assume` |
| E0207 | Unknown field or case |
| E0208 | A structure contains itself |
| E0209 | A [test](#tests) is `main`, or has `pub`, a result, a parameter with `mut` or `move`, or one with a file or an enumeration in it, or something that is not a test calls it |
| E0210 | A `match` does not handle every case and has no `else` |
| E0300 | Type mismatch |
| E0301 | Wrong number of arguments, a field is missing or given twice, also in a `match`, or an enumeration is used like a structure |
| E0302 | Assignment to or lending of an immutable binding, or assignment to the length of an array or to a case |
| E0303 | A path does not return a value |
| E0304 | Unreachable statement, or a case of a `match` that was handled before |
| E0305 | A literal index is outside the array |
| E0306 | An array length is not from 1 to 16777216, a type is too large, a structure owns too many arrays and files, or an enumeration has more than 256 cases |
| E0307 | `mut` or `move` is missing, not allowed or used with a type that does not have it |
| E0308 | A variable that is lent or given away is used in another part of the same call or assignment |
| E0309 | A type that cannot be passed to C or returned from it |
| E0310 | A literal does not fit in `u8` |
| E0311 | An [array of any length](#arrays-of-any-length) that belongs to the caller is kept or replaced, or one is inside another array, or a file is |
| E0312 | An array, a file, or a structure with one, that has an [owner](#memory-and-owners) gets a second one without `move` or `new` |
| E0313 | A variable is used after its array or file was given away |
| E0314 | Something is given away that cannot be |
| E0400 | A function can reach an effect it denies |
| E0401 | A function denies an effect and can reach a C function without a claim about it |
| E0500 | A file to import cannot be found, its path is not allowed, or a file of the library imports one by path |
| E0501 | Files import each other in a circle |
| E0502 | The file does not declare the imported name |
| E0503 | The imported name is private to its file, or is a test |
| E0504 | A public function, structure or enumeration mentions a private structure or enumeration |
| E0505 | The library and `packages` both have the imported name |
| E0506 | A package declares a C function |

## Not in the language yet

Fractions with 32 bits, other integer sizes, methods, slices, comparing, joining and building strings, closures, generics, traits, fields that are private to a file, error handling, arrays of any length inside other arrays, references that can be kept, concurrency, text, structures and other arrays than those of numbers as arguments of C functions, compile-time evaluation, and contracts about memory, waiting or anything else but the four [effects](#contracts) above.

Proposals live in [rfcs](rfcs). An accepted RFC is still not part of the language until it appears above.
