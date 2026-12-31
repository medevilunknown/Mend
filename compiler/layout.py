"""How types are written, and the space their values need.

Types are strings: i64, f64, u8, bool, str, unit, [8 of i64] for an array and the name
of a structure. An enumeration State is enum State, and u8 in the IR. With fields in its cases, it is
like a structure, and its type is only the name. [i64] is an array of any length, for a variable, a parameter or a result.
A structure can have a field of type [i64], and then owns the array: it is given away and
freed as a whole. No array has elements that own something.
A File of the module system is owned in the same way, and is closed instead of freed.
In the IR a register can also refer to a value of some type, which is written &i64
or &[8 of i64]. &[i64] is an address together with a length. A register of type [i64]
is the same, and owns the array: it was made with new and has to be freed once.
"""
from __future__ import annotations

import re
import struct

# Size and alignment in bytes. A str is an address and a size.
SCALARS = {'i64': (8, 8), 'f64': (8, 8), 'u8': (1, 1), 'bool': (1, 1), 'str': (16, 8)}
UNIT = 'unit'
# In front of the name of an enumeration, so that a type says what it is.
ENUM = 'enum '
# The most cases of one.
MOST_CASES = 256
# A call with the name of one of these types makes it from a number of another, as in u8(n) and i64(b).
CONVERSIONS = {'i64': ('u8', 'f64'), 'f64': ('i64',), 'u8': ('i64',)}
# The only function that is part of the language. It takes and gives an f64.
SQUARE_ROOT = 'sqrt'
# An open file: its number, and what it is open for. Programs get the name from the module system.
FILE = 'File@system'
FILE_SIZE = (8, 4, 0)
# The most bytes that one call reads. Some systems refuse to move more than 2 GB at once.
MOST_READ = 2 ** 30
# Why a file is not open, by number. An open one has none.
PROBLEMS = ('', 'does not exist', 'is a folder', 'not allowed', 'too many open files', 'is not a possible name', 'cannot be opened')
IS_FOLDER, NO_NAME, UNKNOWN_PROBLEM = 2, 5, 6
# What the system calls these problems, with their number. Everything else is an unknown one.
REASONS = {'ENOENT': 1, 'ENOTDIR': 1, 'EISDIR': 2, 'EACCES': 3, 'EPERM': 3, 'EROFS': 3, 'EMFILE': 4, 'ENFILE': 4, 'ENAMETOOLONG': 5}
# The bytes of a path, with the zero that ends it in C. Longer ones are not possible on macOS and Linux.
LONGEST_PATH = 4096
# The largest value, in bytes. Two of them already exceed the usual stack.
LIMIT = 2 ** 28
# An array of any length is an address and a length. Its elements are elsewhere.
VIEW = (16, 8)
# How many arrays of any length and files one structure can own, those of the structures inside it included.
MOST_OWNED = 256


def hexadecimal(value):
    """A finite f64 as C and JSON get it, without rounding: 1.5 is 0x1.8000000000000p+0."""
    bits, = struct.unpack('<Q', struct.pack('<d', value))
    sign, power, rest = '-' * (bits >> 63), bits >> 52 & 0x7ff, bits & (1 << 52) - 1
    if not power:
        return f'{sign}0x0.{rest:013x}p{"-1022" if rest else "+0"}'
    return f'{sign}0x1.{rest:013x}p{power - 1023:+d}'


def array_of(length, element):
    return f'[{length} of {element}]' if element else None


def split_array(ty):
    """The length and element type of an array with a fixed length, or None for any other type."""
    if not ty or ty[0] != '[' or not ty[1].isdigit():
        return None
    length, element = ty[1:-1].split(' of ', 1)
    return int(length), element


def any_length(ty):
    """The element type of an array of any length, or None for any other type."""
    return ty[1:-1] if ty and ty[0] == '[' and not ty[1].isdigit() else None


def element_of(ty):
    """The element type of any array, or None."""
    return split_array(ty)[1] if split_array(ty) else any_length(ty)


def innermost(ty):
    """The type inside all arrays."""
    while split_array(ty):
        ty = split_array(ty)[1]
    return ty


def is_enum(ty):
    return bool(ty) and ty.startswith(ENUM)


def in_ir(ty):
    """The type in the IR, which only knows the numbers of cases."""
    return ty and re.sub(ENUM + r'[\w@]+', 'u8', ty)


def shared(cases):
    """Places for the fields of all cases, given the types of the fields of each.

    Returns the types of the places, and the place of each field of each case. A value has only one case, so cases
    share the places of the same type. The number of the case comes before them.
    """
    types, places = ['u8'], []
    for fields in cases:
        taken = []
        for ty in fields:
            at = next((n for n, other in enumerate(types) if n and other == ty and n not in taken), len(types))
            if at == len(types):
                types.append(ty)
            taken.append(at)
        places.append(taken)
    return types, places


def is_composite(ty):
    """Whether values of the type have parts: an array, a structure or a File."""
    return bool(ty) and ty not in SCALARS and ty != UNIT and ty[0] != '&' and not is_enum(ty)


def in_place(ty):
    """Whether values of the type are held where their variable is. The elements of an array of any length are not."""
    return is_composite(ty) and not any_length(ty)


def owned_parts(ty, structs):
    """The ways to the arrays and files that a value owns, each as the numbers of fields. structs has them for each structure."""
    return ((),) if any_length(ty) or ty == FILE else structs.get(ty, ())


def owned_by(fields):
    """The same for every structure that owns something, given the types of the fields of each."""
    found = {}

    def visit(name):
        found[name] = ()
        for ty in fields[name]:
            if ty in fields and ty not in found:
                visit(ty)
        found[name] = tuple((n, *way) for n, ty in enumerate(fields[name]) for way in owned_parts(ty, found))

    for name in fields:
        if name not in found:
            visit(name)
    return {name: ways for name, ways in found.items() if ways}


def owned_types(ty, fields):
    """The type of each array and file that a value owns, given the types of the fields of each structure."""
    found = []
    for way in owned_parts(ty, owned_by(fields)):
        inner = ty
        for number in way:
            inner = fields[inner][number]
        found.append(inner)
    return found


def target(ty):
    """The type of the value that a register refers to, or None."""
    return ty[1:] if ty and ty[0] == '&' else None


def measure(ty, structs):
    """Size, alignment and depth of a type. structs has the same for each structure."""
    if ty in SCALARS:
        return (*SCALARS[ty], 0)
    if is_enum(ty):
        return (*SCALARS['u8'], 0)
    if ty in structs:
        return structs[ty]
    if ty == FILE:
        return FILE_SIZE
    if any_length(ty):
        return (*VIEW, 0)
    length, element = split_array(ty)
    size, align, depth = measure(element, structs)
    return length * size, align, depth + 1


def measure_all(fields):
    """Measure every structure, given the types of the fields of each. The checker has limited how deep they go."""
    found = {}

    def visit(name):
        for ty in map(innermost, fields[name]):
            if ty in fields and ty not in found:
                visit(ty)
        found[name] = measure_struct(fields[name], found)

    for name in fields:
        if name not in found:
            visit(name)
    return found


def measure_struct(types, structs):
    """The same for a structure with fields of these types, laid out in order as in C."""
    end, align, depth = 0, 1, 0
    for ty in types:
        size, needed, inner = measure(ty, structs)
        end = (end + needed - 1) // needed * needed + size
        align, depth = max(align, needed), max(depth, inner)
    return (end + align - 1) // align * align, align, depth + 1
