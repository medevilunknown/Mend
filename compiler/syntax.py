"""Abstract syntax tree. Fields marked derived are filled in by the checker."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any, List, Optional

from .layout import hexadecimal
from .source import Source, Span


def derived():
    return field(default=None, repr=False, compare=False, metadata={'derived': True})


@dataclass(eq=False)
class Node:
    span: Span


@dataclass(eq=False)
class Type(Node):
    name: str
    ty: Any = derived()


@dataclass(eq=False)
class ArrayType(Node):
    length: Optional[int]  # None for any length
    element: Node
    ty: Any = derived()


@dataclass(eq=False)
class Expr(Node):
    pass


@dataclass(eq=False)
class Int(Expr):
    value: int
    ty: Any = derived()


@dataclass(eq=False)
class Float(Expr):
    value: float
    ty: Any = derived()


@dataclass(eq=False)
class Bool(Expr):
    value: bool
    ty: Any = derived()


@dataclass(eq=False)
class Str(Expr):
    value: str
    ty: Any = derived()


@dataclass(eq=False)
class Name(Expr):
    name: str
    ty: Any = derived()
    binding: Any = derived()


@dataclass(eq=False)
class Unary(Expr):
    op: str
    operand: Expr
    ty: Any = derived()


@dataclass(eq=False)
class Binary(Expr):
    op: str
    left: Expr
    right: Expr
    ty: Any = derived()


@dataclass(eq=False)
class Call(Expr):
    name: str
    name_span: Span
    args: List[Expr]
    ty: Any = derived()


@dataclass(eq=False)
class Init(Node):
    """The value for one field of a new structure."""
    name: str
    name_span: Span
    value: Expr


@dataclass(eq=False)
class Make(Expr):
    """A new structure, or a value of a case with fields, as in Found.at(place: 1)."""
    name: str
    name_span: Span
    case: Optional[str]
    case_span: Optional[Span]
    fields: List[Init]
    ty: Any = derived()
    number: Any = derived()     # that of the case


@dataclass(eq=False)
class Array(Expr):
    items: List[Expr]
    ty: Any = derived()


@dataclass(eq=False)
class Fill(Expr):
    """An array with length copies of one value."""
    length: int
    value: Expr
    ty: Any = derived()


@dataclass(eq=False)
class Index(Expr):
    base: Expr
    index: Expr
    ty: Any = derived()


@dataclass(eq=False)
class Field(Expr):
    base: Expr
    name: str
    name_span: Span
    ty: Any = derived()
    owner: Any = derived()  # what the base means if no variable has its name, as in State.start
    case: Any = derived()   # the number of the case that this is, if it is one


@dataclass(eq=False)
class Lend(Expr):
    """An argument that the called function can change. The place is a Name, or an Index or Field that starts at one."""
    place: Expr
    ty: Any = derived()


@dataclass(eq=False)
class Move(Expr):
    """An array that its owner gives away for good. The place is as in Lend, and only a Name is allowed."""
    place: Expr
    ty: Any = derived()


@dataclass(eq=False)
class New(Expr):
    """An array of any length: length copies of a value, or without a length a copy of the array that is the value."""
    length: Optional[Expr]
    value: Expr
    ty: Any = derived()


@dataclass(eq=False)
class Block(Node):
    statements: List[Node]


@dataclass(eq=False)
class Let(Node):
    name: str
    name_span: Span
    mutable: bool
    type: Optional[Type]
    value: Expr
    binding: Any = derived()


@dataclass(eq=False)
class Assign(Node):
    name: str
    name_span: Span
    value: Expr
    binding: Any = derived()


@dataclass(eq=False)
class AssignPlace(Node):
    """An assignment to a part of a value. The place is an Index or Field that starts at a Name."""
    place: Expr
    value: Expr


@dataclass(eq=False)
class Print(Node):
    value: Expr


@dataclass(eq=False)
class CallStatement(Node):
    call: Call


@dataclass(eq=False)
class If(Node):
    condition: Expr
    then: Block
    otherwise: Optional[Block]  # else-if becomes a block holding one If


@dataclass(eq=False)
class Part(Node):
    """A field of a case that a match gives a name."""
    name: str
    binding: Any = derived()


@dataclass(eq=False)
class Arm(Node):
    """What a match does in one case."""
    name: str
    name_span: Span
    parts: List[Part]
    body: Block
    case: Any = derived()   # its number


@dataclass(eq=False)
class Match(Node):
    value: Expr             # a Move if the blocks get the arrays in it for good
    arms: List[Arm]
    otherwise: Optional[Block]


@dataclass(eq=False)
class While(Node):
    condition: Expr
    body: Block


@dataclass(eq=False)
class Return(Node):
    value: Optional[Expr]


@dataclass(eq=False)
class Param(Node):
    name: str
    mutable: bool           # the caller lends a variable. Never for a field
    taken: bool             # the caller gives an array away. Never for a field
    type: Type
    binding: Any = derived()


@dataclass(eq=False)
class Imported(Node):
    """One name of an import. With an alias, this file has another name for it."""
    name: str
    name_span: Span
    alias: Optional[str]
    alias_span: Optional[Span]


@dataclass(eq=False)
class Import(Node):
    names: List[Imported]
    path: str               # from the folder of the first file
    path_span: Span


@dataclass(eq=False)
class Struct(Node):
    public: bool            # other files can import it
    name: str
    name_span: Span
    fields: List[Param]
    types: Any = derived()  # the type of each field by name


@dataclass(eq=False)
class Case(Node):
    """One case of an enumeration. Its name comes first."""
    name: str
    fields: List[Param]
    types: Any = derived()  # the type of each field by name


@dataclass(eq=False)
class Enum(Node):
    public: bool            # other files can import it
    name: str
    name_span: Span
    cases: List[Case]
    numbers: Any = derived()  # the number of each case by name

    @property
    def composite(self):
        """Whether a case has fields. Its values are like structures then, and numbers otherwise."""
        return any(case.fields for case in self.cases)


@dataclass(eq=False)
class Effect(Node):
    name: str


@dataclass(eq=False)
class Function(Node):
    test: bool              # anvil test runs it, and nothing else can call it
    deny: List[Effect]      # the effects its contract rules out
    public: bool            # other files can import it
    name: str
    name_span: Span
    params: List[Param]
    result: Optional[Type]
    body: Block


@dataclass(eq=False)
class Extern(Node):
    """A C function, declared by the header with that name."""
    assume: List[Effect]    # the effects that the program claims it does not have
    header: str
    name: str
    name_span: Span
    params: List[Param]
    result: Optional[Type]


@dataclass(eq=False)
class Program(Node):
    imports: List[Import]
    externs: List[Extern]
    structs: List[Struct]
    enums: List[Enum]
    functions: List[Function]
    source: Source = derived()
    references: Any = derived()  # every Type, Call and Make, and every Field of a Name


def children(node):
    """The expressions directly inside an expression."""
    if isinstance(node, Call):
        return node.args
    if isinstance(node, Array):
        return node.items
    if isinstance(node, Make):
        return [init.value for init in node.fields]
    if isinstance(node, Binary):
        return [node.left, node.right]
    if isinstance(node, Index):
        return [node.base, node.index]
    if isinstance(node, Field):
        return [node.base]
    if isinstance(node, Fill):
        return [node.value]
    if isinstance(node, Unary):
        return [node.operand]
    if isinstance(node, New):
        return [node.value] if node.length is None else [node.length, node.value]
    return [node.place] if isinstance(node, (Lend, Move)) else []


def root(node):
    """The Name that a place starts at, or None if the expression is not a place."""
    if isinstance(node, (Lend, Move)):
        node = node.place
    while isinstance(node, (Index, Field)):
        node = node.base
    return node if isinstance(node, Name) else None


def to_json(program):
    byte_span = program.source.byte_span

    def convert(value):
        if isinstance(value, Span):
            return byte_span(value)
        if isinstance(value, list):
            return [convert(item) for item in value]
        if isinstance(value, Node):
            out = {'kind': type(value).__name__}
            for item in fields(value):
                if not item.metadata.get('derived'):
                    out[item.name] = convert(getattr(value, item.name))
            return out
        return hexadecimal(value) if isinstance(value, float) else value

    return {'schema': 'anvil-ast/0', **program.source.parts(), **convert(program)}
