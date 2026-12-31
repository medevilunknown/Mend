"""Lower the checked tree to IR. Operands are evaluated left to right."""
from __future__ import annotations

from . import ir, syntax as ast
from .layout import CONVERSIONS, FILE, SQUARE_ROOT, any_length, in_ir, is_composite, is_enum, owned_by, owned_parts, shared, split_array
from .modules import EXPECT, IS_OPEN, OPENING, PROBLEM, READ, STANDARD, STOP, WRITE
from .source import Span

OPS = {'+': 'add', '-': 'sub', '*': 'mul', '/': 'div', '%': 'rem', '==': 'eq', '!=': 'ne',
       '<': 'lt', '<=': 'le', '>': 'gt', '>=': 'ge'}


def lower(program):
    structs = [ir.Struct(s.name, [ir.Slot(f.name, in_ir(f.type.ty)) for f in s.fields]) for s in program.structs]
    # The number and type of each field, by the names of the structure and the field, and of the enumeration, the case and the field.
    fields = {s.name: {f.name: (n, f.ty) for n, f in enumerate(s.fields)} for s in structs}
    shapes = []
    for enum in program.enums:
        if enum.composite:
            types, places = shared([[in_ir(ty) for ty in case.types.values()] for case in enum.cases])
            shapes.append((enum, types))
            structs.append(ir.Struct(enum.name, [ir.Slot(f'field{n}' if n else 'case', ty) for n, ty in enumerate(types)]))
            for case, taken in zip(enum.cases, places):
                fields[enum.name, case.name] = {name: (n, types[n]) for name, n in zip(case.types, taken)}
    externs = [ir.Extern(e.name, e.header, [ir.passed(p.type.ty) for p in e.params],
                         e.result.ty if e.result else None, [p.mutable for p in e.params],
                         [effect.name for effect in e.assume], e.name_span)
               for e in program.externs]
    foreign = {e.name for e in externs}
    params = {f.name: [(p.type.ty, p.taken) for p in f.params] for f in program.externs + program.functions}
    params.update({name: [('[u8]', False)] for name in OPENING})
    params[IS_OPEN] = params[PROBLEM] = [(FILE, False)]
    params[READ] = [(FILE, False), ('[u8]', False), ('i64', False)]
    params[WRITE] = [*params[READ], ('i64', False)]
    owning = owned_by({s.name: [f.ty for f in s.fields] for s in structs})
    # The places in an enumeration that own something.
    owners = {enum.name: [n for n, ty in enumerate(types) if owned_parts(ty, owning)] for enum, types in shapes}
    return ir.Module(externs, structs, [_Lowerer(f, fields, foreign, params, owning, owners).run() for f in program.functions], program.source)


class _Lowerer:
    def __init__(self, function, fields, foreign, params, owning, owners):
        self.function, self.fields, self.foreign, self.params = function, fields, foreign, params
        # The structures that own an array.
        self.owning, self.owners = owning, owners
        # Where the arrays are that a block of a match only looks at, by their variables.
        self.seen = {}
        self.slots, self.blocks, self.index = [], [], {}
        self.registers = 0
        self.block = None
        # The slots that hold an array, or a structure with one, which has to be freed.
        self.full = set()

    def run(self):
        f = self.function
        for param in f.params:
            slot = self.bind(param.binding)
            if param.taken:
                self.full.add(slot)
        self.start(self.new_block())
        self.statements(f.body)
        if self.block:
            self.free(self.full, _end(f.body))
            self.end('return', f.body.span)
        return ir.Function(f.name, len(f.params), [p.taken for p in f.params], [p.mutable for p in f.params], in_ir(f.result.ty) if f.result else None,
                           self.slots, self.blocks, f.span, f.test)

    def new_slot(self, name, ty):
        self.slots.append(ir.Slot(name, in_ir(ty)))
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
        self.block.instructions.append(ir.Instruction(op, in_ir(ty), dst, tuple(args), imm, span))
        return dst

    def free(self, slots, span):
        """Free the arrays in these slots, the last one first."""
        for slot in sorted(slots, reverse=True):
            self.emit('free', span, imm=slot)
            self.full.remove(slot)

    def free_unnamed(self, first, span):
        """Free the arrays without a name in the slots from the first one on."""
        self.free({n for n in self.full if n >= first and self.slots[n].name == ir.UNNAMED}, span)

    def statements(self, block):
        first = len(self.slots)
        for node in block.statements:
            before = len(self.slots)
            self.statement(node)
            if self.block:
                self.free_unnamed(before, node.span)
        if self.block:
            self.free({n for n in self.full if n >= first}, _end(block))

    def condition(self, node):
        """A value without parts, after freeing what was made only for it."""
        first = len(self.slots)
        value = self.value(node)
        self.free_unnamed(first, node.span)
        return value

    def finish(self, span, value=()):
        """Return, after freeing every array that is left."""
        self.free(self.full, span)
        self.end('return', span, value)

    def owns(self, ty):
        return any_length(ty) is not None or ty == FILE or ty in self.owning

    def statement(self, node):
        if isinstance(node, (ast.Let, ast.Assign)) and any_length(node.value.ty):
            value = self.owned(node.value)
            slot = self.bind(node.binding) if isinstance(node, ast.Let) else self.index[node.binding]
            self.free({slot} & self.full, node.span)
            self.emit('store', node.span, args=[value], imm=slot)
            self.full.add(slot)
        elif isinstance(node, ast.Assign) and self.owns(node.value.ty):
            self.exchange(node)
        elif isinstance(node, (ast.Let, ast.Assign)) and is_composite(node.value.ty):
            slot = self.bind(node.binding) if isinstance(node, ast.Let) else self.index[node.binding]
            place = self.address(slot, node.name_span)
            if isinstance(node, ast.Let):
                self.construct(node.value, place)
                if self.owns(node.value.ty):
                    self.full.add(slot)
            else:
                self.replace(place, node)
        elif isinstance(node, (ast.Let, ast.Assign)):
            value = self.value(node.value)
            slot = self.bind(node.binding) if isinstance(node, ast.Let) else self.index[node.binding]
            self.emit('store', node.span, args=[value], imm=slot)
        elif isinstance(node, ast.AssignPlace) and self.owns(node.value.ty):
            self.exchange(node)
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
        elif isinstance(node, ast.Match):
            self.match(node)
        elif isinstance(node, ast.While):
            head, before = self.new_block(), set(self.full)
            self.end('jump', node.span, targets=[head])
            self.start(head)
            condition = self.condition(node.condition)
            body, after = self.new_block(), self.new_block()
            self.end('branch', node.condition.span, [condition], [body, after])
            self.start(body)
            leaving = set(self.full)
            self.statements(node.body)
            if self.block:
                # A variable that was empty before the loop is empty before every round.
                self.free(self.full - before, _end(node.body))
                self.end('jump', node.span, targets=[head])
            self.full = leaving
            self.start(after)
        elif node.value is None:
            self.finish(node.span)
        elif any_length(node.value.ty):
            self.finish(node.span, [self.owned(node.value)])
        elif is_composite(node.value.ty):
            # The caller gives the place for the result.
            self.construct(node.value, self.emit('result', node.span, '&' + node.value.ty))
            self.finish(node.span)
        else:
            self.finish(node.span, [self.value(node.value)])

    def conditional(self, node):
        condition = self.condition(node.condition)
        origin, then = self.block, self.new_block()
        self.end('branch', node.condition.span, [condition], [then])
        # The blocks that continue after the statement, each with the slots that are full there.
        exits, before = [], set(self.full)
        self.start(then)
        self.statements(node.then)
        if self.block:
            exits.append((self.block, self.full, _end(node.then)))
        # Without an else, what the first branch gives away still needs a block where it is freed.
        if node.otherwise or exits and before - self.full:
            other, self.full = self.new_block(), before
            origin.terminator.targets.append(other)
            self.start(other)
            if node.otherwise:
                self.statements(node.otherwise)
            if self.block:
                exits.append((self.block, self.full, _end(node)))
        else:
            exits.append((None, before, None))
        self.join(exits, node, origin)

    def match(self, node):
        """Compare with one case after the other. The last block needs no comparison, because the checker found every case."""
        parts, given = is_composite(node.value.ty), None
        if parts:
            if isinstance(node.value, ast.Move):
                given, whole = self.whole(node.value)
                self.full.remove(given)
            else:
                whole = self.reference(node.value)
            value = self.emit('read', node.value.span, 'u8', [self.part(whole, (0, 'u8'), node.value.span)])
        else:
            value = self.condition(node.value)
        before, exits = set(self.full), []
        blocks = [(arm, arm.body) for arm in node.arms] + ([(None, node.otherwise)] if node.otherwise else [])
        for arm, body in blocks:
            other = None
            if body is not blocks[-1][1]:
                same = self.emit('eq', arm.name_span, 'bool', [value, self.case(arm.case, arm.name_span)])
                then, other = self.new_block(), self.new_block()
                self.end('branch', arm.name_span, [same], [then, other])
                self.start(then)
            self.full = set(before)
            owned = self.parts(node.value.ty, arm, whole, given) if arm and arm.parts else set()
            if given is not None and not owned:
                # The block gets no array, so this is the end of the value.
                self.full.add(given)
                self.free({given}, arm.name_span if arm else Span(body.span.start, body.span.start + 1))
            self.statements(body)
            if self.block:
                self.free(owned & self.full, _end(body))
                exits.append((self.block, self.full, _end(body)))
            if other is not None:
                self.start(other)
        self.join(exits, node)

    def parts(self, ty, arm, whole, given):
        """Give a block the fields of its case, and return the slots that own something. given is the slot of a value that ends here."""
        places, owned = self.fields[ty, arm.name], []
        # Copies first, because a value is read only while it is whole.
        for part in arm.parts:
            if self.owns(part.binding.ty):
                owned.append(part)
            else:
                self.taken(part, self.part(whole, places[part.name], part.span))
        if given is None:
            for part in owned:
                self.seen[part.binding] = self.part(whole, places[part.name], part.span)
            return set()
        for part in owned:
            slot, place = self.bind(part.binding), places[part.name]
            if any_length(part.binding.ty):
                self.emit('store', part.span, args=[self.emit('get', part.span, part.binding.ty, [whole], place[0])], imm=slot)
            else:
                self.emit('move', part.span, args=[self.address(slot, part.span), self.part(whole, place, part.span)])
            self.full.add(slot)
        numbers = [places[part.name][0] for part in owned]
        if owned and len(numbers) < len(self.owners[ty]):
            # The places of other cases are empty arrays. They end like any other, so nothing depends on the case.
            for number in numbers:
                self.emit('empty', arm.name_span, args=[whole], imm=number)
            self.emit('free', arm.name_span, imm=given)
        return {self.index[part.binding] for part in owned}

    def taken(self, part, place):
        """Copy a field of a case to a variable. The value it is in can change while the block runs."""
        slot = self.bind(part.binding)
        if is_composite(part.binding.ty):
            self.emit('copy', part.span, args=[self.address(slot, part.span), place])
        else:
            self.emit('store', part.span, args=[self.emit('read', part.span, part.binding.ty, [place])], imm=slot)

    def case(self, number, span):
        return self.emit('narrow', span, 'u8', [self.emit('const', span, 'i64', imm=number)])

    def join(self, exits, node, origin=None):
        """Go on after the blocks of a statement. origin is the block before them, if it can go on without any."""
        # The join block exists only when some path reaches it.
        self.block = None
        if exits:
            both = set.intersection(*(full for _, full, _ in exits))
            for block, full, span in exits:
                if block:
                    self.block, self.full = block, full
                    self.free(full - both, span)
            self.full, after = both, self.new_block()
            for block, _, _ in exits:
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

    def exchange(self, node):
        """Give a variable or a field another array, or a structure that owns one. The old value is freed after the new is finished."""
        if any_length(node.value.ty):
            value, place = self.owned(node.value), node.place
            self.emit('drop', node.span, args=[self.reference(place)])
            number, _ = self.fields[place.base.ty][place.name]
            self.emit('put', node.span, args=[self.reference(place.base), value], imm=number)
            return
        value = self.given(node.value)
        if isinstance(node, ast.AssignPlace):
            place = self.reference(node.place)
            self.emit('drop', node.span, args=[place])
        else:
            to = self.index[node.binding]
            place = self.address(to, node.name_span)
            if to < len(self.function.params):
                # It was lent, so it belongs to the caller and is never empty.
                self.emit('drop', node.span, args=[place])
            else:
                self.free({to} & self.full, node.span)
                self.full.add(to)
        self.emit('move', node.span, args=[place, value])

    def whole(self, node):
        """The slot of a structure that is about to get another owner, and a reference to it. A new one gets a slot."""
        if isinstance(node, (ast.Move, ast.Name)):
            slot = self.index[ast.root(node).binding]
            return slot, self.address(slot, node.span)
        slot = len(self.slots)
        return slot, self.reference(node)

    def given(self, node):
        """A structure that owns an array, for a function or a place that takes it for good."""
        slot, place = self.whole(node)
        self.full.remove(slot)
        return place

    def address(self, slot, span):
        return self.emit('address', span, '&' + self.slots[slot].ty, imm=slot)

    def operand(self, node):
        """The value of an expression, or a reference to it if it has parts."""
        return self.reference(node) if is_composite(node.ty) else self.value(node)

    def arguments(self, call):
        args = []
        for arg, (ty, taken) in zip(call.args, self.params[call.name]):
            if taken:
                args.append(self.owned(arg) if any_length(ty) else self.given(arg))
            else:
                args.append(self.operand(arg))
            if any_length(ty) and split_array(arg.ty):
                args[-1] = self.emit('view', arg.span, '&' + ty, [args[-1]])
        return args

    def owned(self, node):
        """A register that owns an array of any length: a new one, the result of a call or that of a variable."""
        if isinstance(node, (ast.Move, ast.Name)):
            slot = self.index[ast.root(node).binding]
            self.full.remove(slot)
            return self.emit('take', node.span, node.ty, imm=slot)
        if isinstance(node, ast.Call):
            return self.emit('call', node.span, node.ty, self.arguments(node), node.name)
        if node.length is not None:
            length = self.value(node.length)
            return self.emit('new', node.span, node.ty, [length, self.operand(node.value)])
        old = self.reference(node.value)
        if split_array(node.value.ty):
            old = self.emit('view', node.value.span, '&' + node.ty, [old])
        return self.emit('clone', node.span, node.ty, [old])

    def reference(self, node):
        """Where an array, a structure or a part of one is. A new value gets a slot."""
        if isinstance(node, ast.Lend):
            return self.reference(node.place)
        if isinstance(node, ast.Name):
            return self.seen[node.binding] if node.binding in self.seen else self.address(self.index[node.binding], node.span)
        if isinstance(node, ast.Index):
            base = self.reference(node.base)
            return self.emit('index', node.span, '&' + node.ty, [base, self.value(node.index)])
        if isinstance(node, ast.Field) and node.case is None and node.base.ty == 'str':
            return self.emit('bytes', node.span, '&' + node.ty, [self.value(node.base)])
        if isinstance(node, ast.Field) and node.case is None:
            return self.part(self.reference(node.base), self.fields[node.base.ty][node.name], node.span)
        if any_length(node.ty):
            value, slot = self.owned(node), self.new_slot(ir.UNNAMED, node.ty)
            self.emit('store', node.span, args=[value], imm=slot)
            self.full.add(slot)
            return self.address(slot, node.span)
        slot = self.new_slot(ir.UNNAMED, node.ty)
        place = self.address(slot, node.span)
        self.construct(node, place)
        if self.owns(node.ty):
            self.full.add(slot)
        return place

    def construct(self, node, place):
        """Make the value that an expression describes in a place that it does not read."""
        if isinstance(node, (ast.Move, ast.Name)) and self.owns(node.ty):
            self.emit('move', node.span, args=[place, self.given(node)])
        elif isinstance(node, ast.Array):
            element = split_array(node.ty)[1]
            for n, item in enumerate(node.items):
                self.initialize(self.part(place, (n, element), item.span), item)
        elif isinstance(node, ast.Field) and node.case is not None:
            self.tag(place, node.case, node.span, node.ty)
        elif isinstance(node, ast.Make):
            if node.case is not None:
                self.tag(place, node.number, node.case_span, node.name, [self.fields[node.name, node.case][init.name][0] for init in node.fields])
            for init in node.fields:
                number, ty = self.fields[node.name if node.case is None else (node.name, node.case)][init.name]
                if any_length(ty):
                    self.emit('put', init.span, args=[place, self.owned(init.value)], imm=number)
                else:
                    self.initialize(self.part(place, (number, ty), init.span), init.value)
        elif isinstance(node, ast.Fill):
            self.emit('fill', node.span, args=[place, self.operand(node.value)])
        elif isinstance(node, ast.Call) and node.name in STANDARD:
            self.emit('standard', node.span, args=[place], imm=STANDARD.index(node.name))
        elif isinstance(node, ast.Call) and node.name in OPENING:
            self.emit('open_file', node.span, args=[place, *self.arguments(node)], imm=OPENING.index(node.name))
        elif isinstance(node, ast.Call):
            args = self.arguments(node)
            self.emit('call', node.span, args=args + [place], imm=node.name)
        else:
            self.emit('copy', node.span, args=[place, self.reference(node)])

    def tag(self, place, number, span, enum, used=()):
        """Write which case a value with fields has. Places for arrays that it does not use get empty ones."""
        self.emit('write', span, args=[self.part(place, (0, 'u8'), span), self.case(number, span)])
        for other in self.owners[enum]:
            if other not in used:
                self.emit('empty', span, args=[place], imm=other)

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
        if isinstance(node, ast.Field) and node.case is not None:
            return self.case(node.case, node.span)
        if isinstance(node, ast.Name):
            return self.emit('load', node.span, node.ty, imm=self.index[node.binding])
        if isinstance(node, ast.Call) and node.name == SQUARE_ROOT:
            return self.emit('fsqrt', node.span, node.ty, [self.value(node.args[0])])
        if isinstance(node, ast.Call) and node.name == STOP:
            return self.emit('stop', node.span, args=[self.value(node.args[0])])
        if isinstance(node, ast.Call) and node.name == EXPECT:
            return self.expect(node)
        if isinstance(node, ast.Call) and node.name in (IS_OPEN, PROBLEM):
            return self.emit('is_open' if node.name == IS_OPEN else 'problem', node.span, node.ty, self.arguments(node))
        if isinstance(node, ast.Call) and node.name == READ:
            return self.emit('read_file', node.span, 'i64', self.arguments(node))
        if isinstance(node, ast.Call) and node.name == WRITE:
            return self.emit('write_file', node.span, args=self.arguments(node))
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

    def expect(self, node):
        condition = node.args[0]
        op = OPS.get(condition.op) if isinstance(condition, ast.Binary) else None
        # The numbers of cases would say nothing in a message.
        if op not in ir.ORDERED + ir.EQUALITY or is_enum(condition.left.ty):
            return self.emit('expect', node.span, args=[self.value(condition)])
        left = self.value(condition.left)
        right = self.value(condition.right)
        return self.emit('expect', node.span, args=[self.emit(op, condition.span, 'bool', [left, right]), left, right], imm=op)

    def short_circuit(self, node):
        result = self.new_slot(node.op, 'bool')
        left = self.value(node.left)
        self.emit('store', node.span, args=[left], imm=result)
        origin, right = self.block, self.new_block()
        self.end('branch', node.left.span, [left])
        self.start(right)
        self.emit('store', node.span, args=[self.condition(node.right)], imm=result)
        after = self.new_block()
        self.end('jump', node.span, targets=[after])
        origin.terminator.targets += [right, after] if node.op == '&&' else [after, right]
        self.start(after)
        return self.emit('load', node.span, 'bool', imm=result)


def _end(node):
    """The closing brace of a block or a statement."""
    return Span(node.span.end - 1, node.span.end)


def _uses(node, binding):
    """Whether an expression reads a binding."""
    return node.binding is binding if isinstance(node, ast.Name) else any(_uses(part, binding) for part in ast.children(node))
