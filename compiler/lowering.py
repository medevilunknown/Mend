"""Lower the checked tree to IR. Operands are evaluated left to right."""
from __future__ import annotations

from . import ir, syntax as ast
from .checker import Checker
from .arrays import split_array

OPS = {'+': 'add', '-': 'sub', '*': 'mul', '/': 'div', '%': 'rem', '==': 'eq', '!=': 'ne',
       '<': 'lt', '<=': 'le', '>': 'gt', '>=': 'ge'}


def lower(program):
    return ir.Module([_Lowerer(f).run() for f in program.functions], program.source)


class _Lowerer:
    def __init__(self, function):
        self.function = function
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
        return ir.Function(f.name, len(f.params), Checker.known(f.result) if f.result else None,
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
        if isinstance(node, (ast.Let, ast.Assign)) and split_array(node.value.ty):
            self.store_array(node)
        elif isinstance(node, (ast.Let, ast.Assign)):
            value = self.value(node.value)
            slot = self.bind(node.binding) if isinstance(node, ast.Let) else self.index[node.binding]
            self.emit('store', node.span, args=[value], imm=slot)
        elif isinstance(node, ast.AssignItem):
            place = self.address(self.index[node.binding], node.name_span)
            index = self.value(node.index)
            self.emit('set', node.span, args=[place, index, self.value(node.value)])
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
        elif node.value is not None and split_array(node.value.ty):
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

    def store_array(self, node):
        if isinstance(node, ast.Let):
            self.construct(node.value, self.address(self.bind(node.binding), node.name_span))
            return
        # A new array may be made from the elements of the old one, so it is finished first.
        ready = isinstance(node.value, (ast.Name, ast.Fill))
        source = None if ready else self.reference(node.value)
        place = self.address(self.index[node.binding], node.name_span)
        if ready:
            self.construct(node.value, place)
        else:
            self.emit('copy', node.span, args=[place, source])

    def address(self, slot, span):
        return self.emit('address', span, '&' + self.slots[slot].ty, imm=slot)

    def operand(self, node):
        """The value of an expression, or a reference to it if it is an array."""
        return self.reference(node) if split_array(node.ty) else self.value(node)

    def reference(self, node):
        """Where an array is. One without a name gets a slot."""
        if isinstance(node, ast.Name):
            return self.address(self.index[node.binding], node.span)
        place = self.address(self.new_slot('[]', node.ty), node.span)
        self.construct(node, place)
        return place

    def construct(self, node, place):
        """Make the array that an expression describes in a place that it does not read."""
        if isinstance(node, ast.Array):
            for n, item in enumerate(node.items):
                self.emit('put', item.span, args=[place, self.value(item)], imm=n)
        elif isinstance(node, ast.Fill):
            self.emit('fill', node.span, args=[place, self.value(node.value)])
        elif isinstance(node, ast.Call):
            args = [self.operand(arg) for arg in node.args]
            self.emit('call', node.span, args=args + [place], imm=node.name)
        else:
            self.emit('copy', node.span, args=[place, self.reference(node)])

    def value(self, node):
        if isinstance(node, (ast.Int, ast.Bool, ast.Str)):
            return self.emit('const', node.span, node.ty, imm=node.value)
        if isinstance(node, ast.Name):
            return self.emit('load', node.span, node.ty, imm=self.index[node.binding])
        if isinstance(node, ast.Call):
            args = [self.operand(arg) for arg in node.args]
            return self.emit('call', node.span, None if node.ty == 'unit' else node.ty, args, node.name)
        if isinstance(node, ast.Index):
            base = self.reference(node.base)
            return self.emit('item', node.span, node.ty, [base, self.value(node.index)])
        if isinstance(node, ast.Field):
            if not isinstance(node.base, ast.Name):
                self.reference(node.base)
            return self.emit('const', node.span, node.ty, imm=split_array(node.base.ty)[0])
        if isinstance(node, ast.Unary):
            return self.emit('neg' if node.op == '-' else 'not', node.span, node.ty,
                             [self.value(node.operand)])
        if node.op in ('&&', '||'):
            return self.short_circuit(node)
        left = self.value(node.left)
        return self.emit(OPS[node.op], node.span, node.ty, [left, self.value(node.right)])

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
