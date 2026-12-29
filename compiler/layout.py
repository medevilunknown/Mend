"""How types are written, and the space their values need.

Types are strings: i64, u8, bool, str, unit, [8 of i64] for an array and the name
of a structure. [i64] is an array of any length, which only a parameter can have.
In the IR a register can also refer to a value of some type, which is written &i64
or &[8 of i64]. &[i64] is an address together with a length.
"""
from __future__ import annotations

# Size and alignment in bytes. A str is an address and a size.
SCALARS = {'i64': (8, 8), 'u8': (1, 1), 'bool': (1, 1), 'str': (16, 8)}
UNIT = 'unit'
# A number of one of these types becomes the other one with a call, as in u8(n) and i64(b).
CONVERSIONS = {'i64': 'u8', 'u8': 'i64'}
# The largest value, in bytes. Two of them already exceed the usual stack.
LIMIT = 2 ** 28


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


def is_composite(ty):
    """Whether values of the type have parts: an array or a structure."""
    return bool(ty) and ty not in SCALARS and ty != UNIT and ty[0] != '&'


def target(ty):
    """The type of the value that a register refers to, or None."""
    return ty[1:] if ty and ty[0] == '&' else None


def measure(ty, structs):
    """Size, alignment and depth of a type. structs has the same for each structure."""
    if ty in SCALARS:
        return (*SCALARS[ty], 0)
    if ty in structs:
        return structs[ty]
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
