"""Choose values for the parameters of a test, make them smaller, and write them down as bytes and as Mend.

A value is an int, a float, a bool or a str. Arrays are lists, and so are structures, with their fields in order.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct

from .layout import any_length, split_array

SMALLEST, LARGEST = -2 ** 63, 2 ** 63 - 1
WHOLE = (0, 1, -1, 2, 10, 255, 256, SMALLEST, SMALLEST + 1, LARGEST, LARGEST - 1, 2 ** 31, -2 ** 31, 2 ** 53)
FRACTIONS = (0.0, -0.0, 1.0, -1.0, 0.5, 0.1, math.inf, -math.inf, math.nan, 1.7976931348623157e308, -1.7976931348623157e308, 5e-324,
             2.2250738585072014e-308, 2.0 ** 53, 1.0000000000000002)
BYTES = (0, 1, 9, 10, 13, 32, 34, 44, 48, 57, 65, 97, 127, 128, 255)
LETTERS = 'aaabcxyzABZ0019 ,.-_"\\/\n\t\r\0é\u00a0ßλ中🙂'
# The most elements that an array gets which can have any length.
MOST = 64
_MASK = 2 ** 64 - 1


class Dice:
    """Numbers that look random. They depend only on the words, on every system and in every version of Python."""
    def __init__(self, *words):
        self.state = int.from_bytes(hashlib.sha256('\0'.join(map(str, words)).encode()).digest()[:8], 'big')

    def bits(self):
        # SplitMix64
        self.state = self.state + 0x9e3779b97f4a7c15 & _MASK
        mixed = (self.state ^ self.state >> 30) * 0xbf58476d1ce4e5b9 & _MASK
        mixed = (mixed ^ mixed >> 27) * 0x94d049bb133111eb & _MASK
        return mixed ^ mixed >> 31

    def below(self, end):
        return self.bits() % end

    def pick(self, choices):
        return choices[self.below(len(choices))]


def value(ty, fields, dice):
    """A value of the type. Small ones and those at the edges are more likely. fields has the types in each structure."""
    kind = dice.below(8)
    if ty == 'bool':
        return kind < 4
    if ty == 'u8':
        return dice.pick(BYTES) if kind < 4 else dice.below(256)
    if ty == 'i64':
        if kind < 4:
            return dice.below(21) - 10
        if kind < 6:
            return dice.pick(WHOLE)
        # As many small as large ones.
        size = dice.bits() >> 1 + dice.below(63)
        return -size if dice.below(2) else size
    if ty == 'f64':
        if kind < 3:
            return float(dice.below(21) - 10)
        if kind < 5:
            return dice.pick(FRACTIONS)
        if kind < 7:
            return (dice.below(20001) - 10000) / dice.pick((10, 100, 1000))
        return struct.unpack('<d', struct.pack('<Q', dice.bits()))[0]
    if ty == 'str':
        return ''.join(dice.pick(LETTERS) for _ in range(_length(dice)))
    array, element = split_array(ty), any_length(ty)
    if array or element:
        length, element = array or (_length(dice), element)
        if kind == 0 and length:
            # Equal elements are a case of their own.
            few = [value(element, fields, dice) for _ in range(min(length, 1 + dice.below(2)))]
            return [dice.pick(few) for _ in range(length)]
        return [value(element, fields, dice) for _ in range(length)]
    return [value(field, fields, dice) for field in fields[ty]]


def _length(dice):
    return dice.below(4) if dice.below(3) else dice.below(1 + dice.pick((8, 8, 16, MOST)))


def simplest(ty, fields):
    if ty in ('i64', 'u8'):
        return 0
    if ty in ('f64', 'bool', 'str'):
        return {'f64': 0.0, 'bool': False, 'str': ''}[ty]
    if any_length(ty):
        return []
    if split_array(ty):
        length, element = split_array(ty)
        return [simplest(element, fields)] * length
    return [simplest(field, fields) for field in fields[ty]]


def smaller(ty, given, fields):
    """Simpler values, the simplest first. Going from one to the next always ends."""
    if ty in ('i64', 'u8'):
        yield from _smaller_whole(given)
    elif ty == 'bool':
        if given:
            yield False
    elif ty == 'f64':
        yield from _smaller_fraction(given)
    elif ty == 'str':
        yield from _shorter(given)
        for at, letter in enumerate(given):
            if letter != 'a':
                yield given[:at] + 'a' + given[at + 1:]
    elif any_length(ty):
        yield from _shorter(given)
        yield from smaller_parts([any_length(ty)] * len(given), given, fields)
    elif split_array(ty):
        length, element = split_array(ty)
        simple, size = simplest(element, fields), length
        while size:
            for start in range(0, length, size):
                part = given[start:start + size]
                if any(not same(one, simple) for one in part):
                    yield given[:start] + [simple] * len(part) + given[start + size:]
            size //= 2
        yield from smaller_parts([element] * length, given, fields)
    else:
        yield from smaller_parts(fields[ty], given, fields)


def smaller_parts(types, given, fields):
    """Make one part simpler. Equal ones are also changed together, because a mistake can depend on that they are equal."""
    equal = {}
    for at, (ty, part) in enumerate(zip(types, given)):
        equal.setdefault((ty, repr(part)), []).append(at)
    for (ty, _), places in equal.items():
        if len(places) > 1:
            for simpler in smaller(ty, given[places[0]], fields):
                changed = list(given)
                for at in places:
                    changed[at] = simpler
                yield changed
    for at, (ty, part) in enumerate(zip(types, given)):
        for simpler in smaller(ty, part, fields):
            yield [*given[:at], simpler, *given[at + 1:]]


def _smaller_whole(number):
    if number < 0:
        yield 0
        if number != SMALLEST:
            yield -number
    step = abs(number)
    while step:
        yield number - step if number > 0 else number + step
        step //= 2


def _smaller_fraction(number):
    """Whole numbers are simpler than others, then those with fewer digits."""
    if not math.isfinite(number):
        yield from (0.0, 1.0)
        if number != math.inf:
            yield math.inf
    elif number == 0:
        if math.copysign(1, number) < 0:
            yield 0.0
    else:
        yield 0.0
        if number < 0:
            yield -number
        if number == int(number):
            # A step can be too small to change a large one.
            yield from (simpler for simpler in map(float, _smaller_whole(int(number))) if abs(simpler) < abs(number))
            return
        yield 1.0
        yield float(int(number))
        for digits in range(1, 17):
            shorter = float(f'{number:.{digits}g}')
            if len(repr(abs(shorter))) < len(repr(abs(number))):
                yield shorter


def _shorter(given):
    size = len(given)
    while size:
        for start in range(0, len(given), size):
            yield given[:start] + given[start + size:]
        size //= 2


def same(one, other):
    """Whether two values are the same, with 0.0 and -0.0 as different ones and nan equal to itself."""
    return repr(one) == repr(other)


def packed(ty, given, fields):
    """The bytes that the program for tests reads, see CASES in emit_c.py."""
    if ty == 'i64':
        return struct.pack('=q', given)
    if ty == 'f64':
        return struct.pack('=d', given)
    if ty in ('u8', 'bool'):
        return bytes([given])
    if ty == 'str':
        data = given.encode('utf8')
        return struct.pack('=q', len(data)) + data
    element = any_length(ty)
    if element:
        return struct.pack('=q', len(given)) + b''.join(packed(element, part, fields) for part in given)
    if split_array(ty):
        return b''.join(packed(split_array(ty)[1], part, fields) for part in given)
    return b''.join(packed(field, part, fields) for field, part in zip(fields[ty], given))


def written(ty, given, structs, name, kept=False):
    """The value as an expression in Mend. structs has the names and types of the fields of each structure,
    name gives a structure the name it has in the file, and kept is true inside a structure, which owns its arrays."""
    if ty == 'i64':
        return str(given)
    if ty == 'u8':
        return f'u8({given})'
    if ty == 'bool':
        return 'true' if given else 'false'
    if ty == 'str':
        # A line break in a program would end the literal, and other invisible characters would confuse a reader.
        text = json.dumps(given, ensure_ascii=False)
        return ''.join(letter if letter.isprintable() else f'\\u{ord(letter):04x}' for letter in text)
    if ty == 'f64':
        if math.isnan(given):
            return '0.0 / 0.0'
        if math.isinf(given):
            return '1.0 / 0.0' if given > 0 else '-1.0 / 0.0'
        text = repr(given)
        return text.replace('e', '.0e') if 'e' in text and '.' not in text else text
    if ty in structs:
        return f'{name(ty)}(' + ', '.join(f'{field}: {written(inner, part, structs, name, True)}'
                                          for (field, inner), part in zip(structs[ty], given)) + ')'
    element = any_length(ty) or split_array(ty)[1]
    owned = 'new ' if any_length(ty) and kept else ''
    if not given:
        types = {key: [inner for _, inner in parts] for key, parts in structs.items()}
        return f'new [0 of {written(element, simplest(element, types), structs, name)}]'
    if len(given) > 3 and all(same(part, given[0]) for part in given):
        return f'{owned}[{len(given)} of {written(element, given[0], structs, name)}]'
    return owned + '[' + ', '.join(written(element, part, structs, name) for part in given) + ']'
