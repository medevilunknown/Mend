"""Types are strings: i64, bool, str, unit, and [8 of i64] for an array.

In the IR a register can also refer to an array, which is written &[8 of i64].
"""
from __future__ import annotations


def array_of(length, element):
    return f'[{length} of {element}]' if element else None


def split_array(ty):
    """The length and element type of an array, or None for any other type."""
    if not ty or ty[0] != '[':
        return None
    length, element = ty[1:-1].split(' of ', 1)
    return int(length), element


def split_reference(ty):
    """The length and element type of the array that a register refers to, or None."""
    return split_array(ty[1:]) if ty and ty[0] == '&' else None
