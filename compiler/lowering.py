"""Lower the checked tree to IR. Operands are evaluated left to right."""
from __future__ import annotations

from . import ir, syntax as ast
from .layout import CONVERSIONS, any_length, is_composite, split_array

OPS = {'+': 'add', '-': 'sub', '*': 'mul', '/': 'div', '%': 'rem', '==': 'eq', '!=': 'ne',
       '<': 'lt', '<=': 'le', '>': 'gt', '>=': 'ge'}


def lower(program):
    structs = [ir.Struct(s.name, [ir.Slot(f.name, f.type.ty) for f in s.fields]) for s in program.structs]
    # The number and type of each field, by the names of the structure and the field.
    fields = {s.name: {f.name: (n, f.ty) for n, f in enumerate(s.fields)} for s in structs}
    externs = [ir.Extern(e.name, e.header, [ir.passed(p.type.ty) for p in e.params],
                         e.result.ty if e.result else None, [p.mutable for p in e.params],
                         [effect.name for effect in e.assume], e.name_span)
               for e in program.externs]
    foreign = {e.name for e in externs}
    params = {f.name: [p.type.ty for p in f.params] for f in program.externs + program.functions}
    return ir.Module(externs, structs, [_Lowerer(f, fields, foreign, params).run() for f in program.functions], program.source)


class _Lowerer:
    def __init__(self, function, fields, foreign, params):
        self.function, self.fields, self.foreign, self.params = function, fields, foreign, params
        self.slots, self.blocks, self.index = [], [], {}
        self.registers = 0
        self.block = None

    def run(self):
        f = self.function
        for param in f.params:
            self.bind(param.binding)
        self.start(self.new_block())
        self.statements(f.body)
        if self.block:
            self.end('return', f.body.span)
        return ir.Function(f.name, len(f.params), f.result.ty if f.result else None,
                           self.slots, self.blocks, f.span)

    def new_slot(self, name, ty):
        self.slots.append(ir.Slot(name, ty))
        return len(self.slots) - 1

    def bind(self, binding):
        self.index[binding] = self.new_slot(binding.name, binding.ty)
        return self.index[binding]

    def new_block(self):
        self.blocks.append(ir.Block())
        return len(self.blocks) - 1

    def start(self, index):
        self.block = self.blocks[index]

    def end(self, kind, span, args=(), targets=()):
        self.block.terminator = ir.Terminator(kind, tuple(args), list(targets), span)
        self.block = None

    def emit(self, op, span, ty=None, args=(), imm=None):
        dst = None
        if ty is not None:
            dst, self.registers = self.registers, self.registers + 1
        self.block.instructions.append(ir.Instruction(op, ty, dst, tuple(args), imm, span))
        return dst

    def statements(self, block):
        for node in block.statements:
            self.statement(node)

    def statement(self, node):
        if isinstance(node, (ast.Let, ast.Assign)) and is_composite(node.value.ty):
            slot = self.bind(node.binding) if isinstance(node, ast.Let) else self.index[node.binding]
            place = self.address(slot, node.name_span)
            if isinstance(node, ast.Let):
                self.construct(node.value, place)
            else:
                self.replace(place, node)
        elif isinstance(node, (ast.Let, ast.Assign)):
            value = self.value(node.value)
            slot = self.bind(node.binding) if isinstance(node, ast.Let) else self.index[node.binding]
            self.emit('store', node.span, args=[value], imm=slot)
        elif isinstance(node, ast.AssignPlace):
            place = self.reference(node.place)
            if is_composite(node.value.ty):
                self.replace(place, node)
            else:
                self.emit('write', node.span, args=[place, self.value(node.value)])
        elif isinstance(node, ast.Print):
            self.emit('print', node.span, args=[self.value(node.value)])
        elif isinstance(node, ast.CallStatement):
            self.operand(node.call)
        elif isinstance(node, ast.If):
            self.conditional(node)
        elif isinstance(node, ast.While):
            head = self.new_block()
            self.end('jump', node.span, targets=[head])
            self.start(head)
            condition = self.value(node.condition)
            body, after = self.new_block(), self.new_block()
            self.end('branch', node.condition.span, [condition], [body, after])
            self.start(body)
            self.statements(node.body)
            if self.block:
                self.end('jump', node.span, targets=[head])
            self.start(after)
        elif node.value is not None and is_composite(node.value.ty):
            # The caller gives the place for the result.
            self.construct(node.value, self.emit('result', node.span, '&' + node.value.ty))
            self.end('return', node.span)
        else:
            self.end('return', node.span, [] if node.value is None else [self.value(node.value)])

    def conditional(self, node):
        condition = self.value(node.condition)
        origin, then = self.block, self.new_block()
        self.end('branch', node.condition.span, [condition], [then])
        exits = []
        self.start(then)
        self.statements(node.then)
        if self.block:
            exits.append(self.block)
        if node.otherwise:
            other = self.new_block()
            origin.terminator.targets.append(other)
            self.start(other)
            self.statements(node.otherwise)
            if self.block:
                exits.append(self.block)
        else:
            exits.append(None)
        # The join block exists only when some path reaches it.
        self.block = None
        if exits:
            after = self.new_block()
            for block in exits:
                if block is None:
                    origin.terminator.targets.append(after)
                else:
                    block.terminator = ir.Terminator('jump', (), [after], node.span)
            self.start(after)

    def replace(self, place, node):
        """Assign an array or structure to a place that has a value."""
        name = ast.root(node.place) if isinstance(node, ast.AssignPlace) else node
        made = isinstance(node.value, (ast.Array, ast.Make, ast.Call))
        if not made or not _uses(node.value, name.binding):
            self.construct(node.value, place)
        else:
            # The new value is made from the old one, so it is finished in another place first.
            self.emit('copy', node.span, args=[place, self.reference(node.value)])

    def address(self, slot, span):
        return self.emit('address', span, '&' + self.slots[slot].ty, imm=slot)

    def operand(self, node):
        """The value of an expression, or a reference to it if it has parts."""
        return self.reference(node) if is_composite(node.ty) else self.value(node)

    def arguments(self, call):
        args = []
        for arg, ty in zip(call.args, self.params[call.name]):
            args.append(self.operand(arg))
            if any_length(ty) and split_array(arg.ty):
                args[-1] = self.emit('view', arg.span, '&' + ty, [args[-1]])
        return args

    def reference(self, node):
        """Where an array, a structure or a part of one is. A new value gets a slot."""
        if isinstance(node, ast.Lend):
            return self.reference(node.place)
        if isinstance(node, ast.Name):
            return self.address(self.index[node.binding], node.span)
        if isinstance(node, ast.Index):
            base = self.reference(node.base)
            return self.emit('index', node.span, '&' + node.ty, [base, self.value(node.index)])
        if isinstance(node, ast.Field):
            return self.part(self.reference(node.base), self.fields[node.base.ty][node.name], node.span)
        place = self.address(self.new_slot(ir.UNNAMED, node.ty), node.span)
        self.construct(node, place)
        return place

    def construct(self, node, place):
        """Make the value that an expression describes in a place that it does not read."""
        if isinstance(node, ast.Array):
            element = split_array(node.ty)[1]
            for n, item in enumerate(node.items):
                self.initialize(self.part(place, (n, element), item.span), item)
        elif isinstance(node, ast.Make):
            for init in node.fields:
                self.initialize(self.part(place, self.fields[node.name][init.name], init.span), init.value)
        elif isinstance(node, ast.Fill):
            self.emit('fill', node.span, args=[place, self.operand(node.value)])
        elif isinstance(node, ast.Call):
            args = self.arguments(node)
            self.emit('call', node.span, args=args + [place], imm=node.name)
        else:
            self.emit('copy', node.span, args=[place, self.reference(node)])

    def part(self, place, part, span):
        """Refer to an element or field, given its number and type."""
        number, ty = part
        return self.emit('part', span, '&' + ty, [place], number)

    def initialize(self, place, node):
        if is_composite(node.ty):
            self.construct(node, place)
        else:
            self.emit('write', node.span, args=[place, self.value(node)])

    def value(self, node):
        if isinstance(node, (ast.Int, ast.Float, ast.Bool, ast.Str)):
            return self.emit('const', node.span, node.ty, imm=node.value)
        if isinstance(node, ast.Name):
            return self.emit('load', node.span, node.ty, imm=self.index[node.binding])
        if isinstance(node, ast.Call) and node.name in CONVERSIONS:
            op = {'u8': 'narrow', 'f64': 'round'}.get(node.name) or ('truncate' if node.args[0].ty == 'f64' else 'widen')
            return self.emit(op, node.span, node.ty, [self.value(node.args[0])])
        if isinstance(node, ast.Call):
            args = self.arguments(node)
            return self.emit('foreign' if node.name in self.foreign else 'call', node.span, None if node.ty == 'unit' else node.ty, args, node.name)
        if isinstance(node, ast.Field) and any_length(node.base.ty):
            return self.emit('length', node.span, node.ty, [self.reference(node.base)])
        if isinstance(node, ast.Field) and split_array(node.base.ty):
            if not isinstance(node.base, ast.Name):
                self.reference(node.base)
            return self.emit('const', node.span, node.ty, imm=split_array(node.base.ty)[0])
        if isinstance(node, (ast.Index, ast.Field)):
            return self.emit('read', node.span, node.ty, [self.reference(node)])
        if isinstance(node, ast.Unary):
            return self.emit('not' if node.op == '!' else 'fneg' if node.ty == 'f64' else 'neg', node.span, node.ty,
                             [self.value(node.operand)])
        if node.op in ('&&', '||'):
            return self.short_circuit(node)
        left = self.value(node.left)
        return self.emit('f' * (node.ty == 'f64') + OPS[node.op], node.span, node.ty, [left, self.value(node.right)])

    def short_circuit(self, node):
        result = self.new_slot(node.op, 'bool')
        left = self.value(node.left)
        self.emit('store', node.span, args=[left], imm=result)
        origin, right = self.block, self.new_block()
        self.end('branch', node.left.span, [left])
        self.start(right)
        self.emit('store', node.span, args=[self.value(node.right)], imm=result)
        after = self.new_block()
        self.end('jump', node.span, targets=[after])
        origin.terminator.targets += [right, after] if node.op == '&&' else [after, right]
        self.start(after)
        return self.emit('load', node.span, 'bool', imm=result)


def _uses(node, binding):
    """Whether an expression reads a binding."""
    return node.binding is binding if isinstance(node, ast.Name) else any(_uses(part, binding) for part in ast.children(node))
