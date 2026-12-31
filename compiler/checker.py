"""Name resolution, type checking, mutability and return paths.

Checking continues after an error. A type of None means unknown: something was
already reported, so nothing more is said about that value.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import modules, syntax as ast
from .effects import EFFECTS
from .source import Diagnostic, Span
from .layout import CONVERSIONS, ENUM, FILE, LIMIT, MOST_CASES, MOST_OWNED, SCALARS, SQUARE_ROOT, UNIT, any_length, array_of, element_of, in_ir, innermost, is_composite, is_enum, measure, measure_struct, shared, split_array
from .parsing import MAX_DEPTH

# Functions of the compiler with one value: its type, and that of the result.
BUILT_IN = {SQUARE_ROOT: ('f64', 'f64'), modules.STOP: ('u8', UNIT), modules.EXPECT: ('bool', UNIT)}
# Those with other parameters: the type of each and what is written before it, and the type of the result.
SYSTEM = {**{name: ((), FILE) for name in modules.STANDARD}, **{name: ((('[u8]', ''),), FILE) for name in modules.OPENING},
          modules.IS_OPEN: (((FILE, ''),), 'bool'), modules.PROBLEM: (((FILE, ''),), 'str'),
          modules.READ: (((FILE, 'mut'), ('[u8]', 'mut'), ('i64', '')), 'i64'),
          modules.WRITE: (((FILE, 'mut'), ('[u8]', ''), ('i64', ''), ('i64', '')), UNIT)}

# What owns an array that a match looks at, if that is not a variable.
NAMELESS = 'a value without a name'


@dataclass(eq=False)
class Binding:
    name: str
    ty: str | None
    mutable: bool
    span: Span
    param: bool = False
    taken: bool = False
    owning: bool = False    # its type is for an array of any length, a File, or a structure with one
    field: bool = False     # a match took it from a case
    lender: str | None = None   # what still owns that, if a match only looks at it

    @property
    def owner(self):
        """Whether it owns that, which can then be given away and is freed at the end."""
        return self.owning and not self.lender and (self.taken or not self.param)


def check(program, library=False):
    """Annotate the tree in place and return it. Raises a Diagnostic with every error. A library has no main function."""
    checker = Checker(program, library)
    checker.run()
    if checker.errors:
        first, *others = sorted(checker.errors, key=lambda error: error.span.start)
        first.others = others
        raise first
    return program


class Checker:
    def __init__(self, program, library=False):
        self.program, self.library = program, library
        # The names are unique from here on. Messages show them as they are written.
        self.errors, self.unknown = modules.resolve(program)
        self.show = modules.reader(program.source, modules.names(program))
        # Structures and functions. Holds None for a duplicate name, because a use may mean either one.
        self.names = {}
        # The size, alignment and depth of each structure.
        self.sizes = {}
        # How many arrays and files each type with a name owns, for those that own any, and which of them own only files.
        self.owned_parts, self.only_files = {FILE: 1}, {FILE}
        # Every type with a file in it.
        self.with_file = {FILE}
        # Every structure with an enumeration in it.
        self.with_enum = set()
        self.scopes = []
        self.function = None
        # Reported once: unknown functions and structures in the program, unknown bindings in a function.
        self.not_declared, self.no_binding = set(), set()
        self.value_returned = False
        # The arrays that were given away on some path to this point, by the span that declares the variable:
        # its name and where that happened.
        self.gone = {}
        # The variables that own what a block of a match looks at: where the block starts and whether it could take it.
        self.looked = {}

    def fail(self, code, span, message, *notes):
        self.errors.append(Diagnostic(self.program.source, code, span, self.show(message),
                                      [(at, self.show(text)) for at, text in notes]))

    def run(self):
        first = {}
        for item in sorted(self.program.externs + self.program.structs + self.program.enums + self.program.functions, key=lambda item: item.span.start):
            kind = {ast.Struct: 'structure', ast.Enum: 'enumeration'}.get(type(item), 'function')
            if item.name in CONVERSIONS or kind != 'function' and (item.name in SCALARS or item.name == UNIT):
                self.fail('E0203', item.name_span, f'{item.name} is a built-in type')
                continue
            if item.name == SQUARE_ROOT:
                self.fail('E0203', item.name_span, f'{item.name} is a built-in function')
                continue
            earlier = first.setdefault(item.name, item)
            self.names[item.name] = item if earlier is item else None
            if earlier is not item:
                self.fail('E0203', item.name_span, f'duplicate {kind} {item.name}',
                          (earlier.name_span, 'first defined here'))
        self.names.update(dict.fromkeys(self.unknown))
        main = next((f for f in self.program.functions if f.name == 'main'), None)
        if main is None:
            end = self.program.span.end
            if not self.library:
                self.fail('E0204', Span(end, end), 'expected a function named main')
        self.enumerations()
        self.structures()
        # Signatures first, so calls may refer to functions defined later.
        for function in self.program.externs:
            self.extern(function)
        for function in self.program.functions:
            for param in function.params:
                self.annotation(param.type)
                self.lendable(param)
            if function.result:
                self.annotation(function.result)
            self.effects(function.deny, 'denied')
            if function.test:
                self.test(function)
        if main and not main.test:
            self.entry(main)
        for function in self.program.functions:
            self.check_function(function)

    def entry(self, main):
        """Check what main takes. An unknown type was already reported."""
        fits = all(param.type.ty in ('[str]', None) and not param.mutable and not param.taken for param in main.params)
        if len(main.params) > 1 or main.result or not fits:
            self.fail('E0204', main.name_span, 'main takes nothing or one [str], and returns nothing')

    def test(self, function):
        wrong = ('main cannot be a test' if function.name == 'main' else
                 'a test is private to its file, remove pub' if function.public else
                 'a test takes its parameters without mut or move' if any(p.mutable or p.taken for p in function.params) else
                 'no value can be chosen for a File' if any(p.type.ty in self.with_file for p in function.params) else
                 'no value can be chosen for an enumeration yet' if any(self.has_enum(p.type.ty) for p in function.params) else
                 'a test returns nothing, use expect to check something' if function.result else None)
        if wrong:
            self.fail('E0209', function.name_span, wrong)

    def effects(self, effects, verb):
        seen = set()
        for effect in effects:
            if effect.name not in EFFECTS:
                self.fail('E0206', effect.span, f'unknown effect {effect.name}, expected io, arithmetic, recursion, copy, alloc or free')
            elif effect.name in seen:
                self.fail('E0206', effect.span, f'{effect.name} is {verb} twice')
            seen.add(effect.name)

    def lendable(self, param):
        if param.mutable and param.type.ty and not is_composite(param.type.ty):
            self.fail('E0307', _name_span(param),
                      f'mut lends an array or a structure, found {param.type.ty}. Return the new value instead')
        if param.taken and param.type.ty and not self.owns(param.type.ty):
            self.fail('E0307', _name_span(param),
                      f'move takes an array of any length or a structure that owns one, found {param.type.ty}. Remove move')

    def owns(self, ty):
        """Whether a value of the type owns an array of any length or a file: it is one, or a structure with one inside."""
        return any_length(ty) is not None or ty in self.owned_parts

    def extern(self, function):
        """Check the declaration of a C function. The C compiler compares it with the header."""
        self.effects(function.assume, 'assumed')
        names = {}
        for param in function.params:
            ty = self.annotation(param.type)
            if param.taken:
                self.fail('E0309', _name_span(param), 'C cannot take an array for good, remove move')
                param.taken = False
            if ty not in (*CONVERSIONS, 'bool', None) and element_of(ty) not in CONVERSIONS:
                self.fail('E0309', param.type.span,
                          f'only numbers, bool and arrays of numbers can be passed to C so far, found {ty}')
            self.lendable(param)
            if param.name in names:
                self.fail('E0201', _name_span(param), f'duplicate binding {param.name}',
                          (names[param.name], 'first bound here'))
            names.setdefault(param.name, _name_span(param))
        if function.result and self.annotation(function.result) not in (*CONVERSIONS, 'bool', None):
            self.fail('E0309', function.result.span, f'only numbers and bool can come from C so far, found {function.result.ty}')

    def has_enum(self, ty):
        ty = innermost(any_length(ty) or ty)
        return is_enum(ty) or ty in self.with_enum

    def enumerations(self):
        for enum in self.program.enums:
            enum.numbers, spans = {}, {}
            for number, case in enumerate(enum.cases):
                if case.name in spans:
                    self.fail('E0201', case.span, f'duplicate case {case.name}', (spans[case.name], 'first declared here'))
                enum.numbers.setdefault(case.name, number)
                spans.setdefault(case.name, case.span)
            for case in enum.cases:
                self.fields(case)
            if len(enum.cases) > MOST_CASES:
                self.fail('E0306', enum.name_span, f'{enum.name} has more than {MOST_CASES} cases')

    def fields(self, item):
        """Resolve the types of the fields of a structure or a case."""
        item.types, spans = {}, {}
        for field in item.fields:
            ty = field.type.ty = self.written(field.type)
            if field.name in spans:
                self.fail('E0201', _name_span(field), f'duplicate field {field.name}',
                          (spans[field.name], 'first declared here'))
                ty = ty if ty == item.types[field.name] else None
            spans.setdefault(field.name, _name_span(field))
            item.types[field.name] = ty

    def structures(self):
        """Measure each structure and each enumeration with fields after those inside it."""
        for struct in self.program.structs:
            self.fields(struct)
        items = self.program.structs + [enum for enum in self.program.enums if enum.composite]
        # Without recursion, because a chain of structures can be long.
        open_structs = set()
        for root in items:
            if self.names.get(root.name) is not root or root.name in self.sizes:
                continue
            open_structs.add(root.name)
            stack = [(root, iter(_fields(root)))]
            while stack:
                struct, rest = stack[-1]
                holder, field = next(rest, (None, None))
                if field is None:
                    self.sizes[struct.name] = self.measured(struct)
                    open_structs.remove(struct.name)
                    stack.pop()
                    continue
                inner = innermost(any_length(field.type.ty) or field.type.ty)
                if inner in open_structs:
                    self.fail('E0208', field.type.span, f'{inner} contains itself')
                    field.type.ty = holder.types[field.name] = None
                elif is_composite(inner) and inner != FILE and inner not in self.sizes:
                    open_structs.add(inner)
                    stack.append((self.names[inner], iter(_fields(self.names[inner]))))

    def measured(self, struct):
        """The size, alignment and depth of a structure. Fields that were reported do not count."""
        enum = isinstance(struct, ast.Enum)
        for holder, field in _fields(struct):
            ty = field.type.ty
            if ty and not self.sized(ty, field.type.span):
                field.type.ty = holder.types[field.name] = None
        types = [field.type.ty for _, field in _fields(struct)]
        if enum or any(self.has_enum(ty) for ty in types):
            self.with_enum.add(struct.name)
        places = [ty for ty in types if ty]
        if enum:
            places, _ = shared([[ty for ty in map(in_ir, case.types.values()) if ty] for case in struct.cases])
        owned = sum(any_length(ty) is not None or self.owned_parts.get(ty, 0) for ty in places)
        if owned > MOST_OWNED:
            self.fail('E0306', struct.name_span, f'{struct.name} owns more than {MOST_OWNED} arrays and files')
        elif owned:
            self.owned_parts[struct.name] = owned
            if all(ty in self.only_files for ty in types if self.owns(ty)):
                self.only_files.add(struct.name)
            if self.with_file.intersection(types):
                self.with_file.add(struct.name)
        found = measure_struct(places, self.sizes)
        return found if self.within_limits(struct.name, found, struct.name_span) else (0, 1, 0)

    def within_limits(self, ty, found, span):
        size, _, depth = found
        if size > LIMIT:
            self.fail('E0306', span, f'{ty} needs more than {LIMIT} bytes')
        elif depth > MAX_DEPTH:
            self.fail('E0101', span, f'nesting exceeds {MAX_DEPTH} levels')
        return size <= LIMIT and depth <= MAX_DEPTH

    def fits(self, ty, span):
        """A type, or None after reporting that its values are too large, or that it is an array of owners."""
        ok = ty and not (split_array(ty) and self.owner_inside(ty, span)) and self.within_limits(ty, measure(ty, self.sizes), span)
        return ty if ok else None

    def owner_inside(self, ty, span):
        """Report an array with elements that own something."""
        element = innermost(ty)
        if not self.owns(element):
            return False
        self.fail('E0311', span, 'a File cannot be inside an array yet' if element == FILE else
                  f'{element} owns a file, so it cannot be inside an array yet' if element in self.only_files else _inside_array(element))
        return True

    def sized(self, ty, span):
        """The same for a type that can be an array of any length."""
        return self.unsized(any_length(ty), span) if any_length(ty) else self.fits(ty, span)

    def written(self, node):
        """The type that an annotation names, which can be an array of any length. Its size is not checked."""
        if isinstance(node, ast.ArrayType) and node.length is None:
            element = self.named(node.element)
            return element and f'[{element}]'
        return self.named(node)

    def named(self, node):
        """The type that an annotation names, reporting it if there is none."""
        if isinstance(node, ast.ArrayType):
            if node.length is None:
                self.named(node.element)
                self.fail('E0311', node.span, _inside_array('[]'))
                return None
            return array_of(node.length, self.named(node.element))
        if node.name in SCALARS or node.name == FILE or isinstance(self.names.get(node.name), ast.Struct):
            return node.name
        if isinstance(self.names.get(node.name), ast.Enum):
            return self.outcome(self.names[node.name])
        if self.names.get(node.name, node) is not None:
            self.fail('E0205', node.span, f'unknown type {node.name}, expected i64, f64, u8, bool, str, a structure or an enumeration')
        return None

    def annotation(self, node):
        """The type of a variable, a parameter or a result, which can be an array of any length."""
        node.ty = self.sized(self.written(node), node.span)
        return node.ty

    def unsized(self, element, span):
        """The type of an array of any length, or None after reporting that its elements are too large."""
        fits = element and not self.owner_inside(element, span) and self.within_limits(f'[{element}]', measure(array_of(1, element), self.sizes), span)
        return f'[{element}]' if fits else None

    def result(self, function):
        return function.result.ty if function.result else UNIT

    def check_function(self, function):
        self.function = function
        self.scopes = [{}]
        self.no_binding, self.value_returned, self.gone, self.looked = set(), False, {}, {}
        for param in function.params:
            param.binding = self.declare(param.name, param.type.ty, param.mutable, _name_span(param), True, param.taken)
        result = self.result(function)
        if not self.block(function.body) and result not in (UNIT, None):
            self.fail('E0303', function.name_span, f'{function.name} can finish without returning {result}')

    def lookup(self, name):
        return next((scope[name] for scope in reversed(self.scopes) if name in scope), None)

    def declare(self, name, ty, mutable, span, param=False, taken=False):
        earlier = self.lookup(name)
        if earlier:
            self.fail('E0201', span, f'duplicate binding {name}', (earlier.span, 'first bound here'))
            # Later uses may mean either one, so complain about neither.
            ty = ty if ty == earlier.ty else None
            mutable, span, param, taken = mutable or earlier.mutable, earlier.span, earlier.param, earlier.taken
        binding = self.scopes[-1][name] = Binding(name, ty, mutable, span, param, taken, self.owns(ty))
        return binding

    def resolve(self, name, span):
        binding = self.lookup(name)
        if binding is None and name not in self.no_binding:
            self.no_binding.add(name)
            self.fail('E0200', span, f'unknown binding {name}')
        return binding

    def require(self, node, expected, also=None, looks=False):
        """Check an expression against the type its place needs, if that is known.

        A value of type also is wrong too, but was reported with its neighbour. A parameter that only looks at an
        array of any length also takes one with a fixed length.
        """
        found = self.expression(node)
        fits = looks and found and any_length(expected) and element_of(found) == any_length(expected)
        if None not in (found, expected) and found not in (expected, also) and not fits:
            self.mismatch(node, expected, found)
        return found

    def mismatch(self, node, expected, found):
        hint = f', convert it with {expected}(...)' if found in CONVERSIONS.get(expected, ()) else ''
        if split_array(found) and split_array(found)[1] == any_length(expected):
            hint = ', write new before it'
        elif found == 'str' and expected == '[u8]':
            hint = ', write .bytes after it'
        self.fail('E0300', node.span, f'expected {expected}, found {found}{hint}')

    def value(self, node):
        """Check an expression that has to produce something."""
        ty = self.expression(node)
        if ty == UNIT:
            self.fail('E0300', node.span, 'expected a value, found unit')
            return None
        return ty

    def kept(self, node):
        """Check an expression whose value becomes an element."""
        ty = self.value(node)
        return None if ty and self.owner_inside(ty, node.span) else ty

    def owned(self, node, ty, returned=False):
        """Check that a value gets a new owner only if nothing else owns it. A return gives a variable away by itself."""
        if node.ty != ty or not self.owns(ty) or not isinstance(node, (ast.Name, ast.Field, ast.Index)):
            return
        if isinstance(node, ast.Field) and node.case is not None:
            return
        copy = any_length(ty) is not None
        if not isinstance(node, ast.Name):
            root = ast.root(node)
            whole = f'a part of {root.name}' if root else 'only a part of a value'
            self.fail('E0312', node.span, f'this is {whole}, ' + ('write new before it to copy it' if copy else 'so it cannot get another owner'))
        elif not node.binding.owner:
            self.fail('E0311', node.span, f'{node.name} belongs to {node.binding.lender or "the caller"}, '
                      + (f'write new {node.name} to copy it' if copy else 'so it cannot get another owner'))
        elif returned:
            if self.unlooked(node.binding, node.span, 'be given away'):
                self.gone[node.binding.span] = node.name, node.span
        else:
            self.fail('E0312', node.span, f'{node.name} owns its {"file" if ty in self.only_files else "array"}, write move {node.name} to give it away'
                      + f' or new {node.name} to copy it' * copy)

    def used(self, node):
        """Report the use of a variable whose array was given away, once."""
        if node.binding and node.binding.span in self.gone:
            _, where = self.gone.pop(node.binding.span)
            self.fail('E0313', node.span, f'{node.name} was given away', (where, 'given away here'))

    def unlooked(self, binding, span, what):
        """Check that no block around this looks at an array that the variable owns."""
        if binding and binding.span in self.looked:
            where, hint = self.looked[binding.span]
            self.fail('E0308', span, f'{binding.name} cannot {what} while this block looks at a part of it', (where, 'the block starts here' + hint))
            return False
        return True

    def give(self, node):
        """Check move and remember that the variable has no array any more."""
        ty, name = self.expression(node.place), ast.root(node)
        binding = name.binding
        if isinstance(node.place, ast.Field) and node.place.case is not None:
            self.fail('E0314', node.span, 'move is only for an array without a length or a structure that owns one, '
                      f'but {name.name}.{node.place.name} is a case')
        if not ty or not binding:
            return None
        if _in_text(node.place):
            self.fail('E0314', node.span, 'the bytes of a str cannot be given away, write new instead of move to copy them')
        elif not self.owns(ty):
            what = f'a part of {name.name}' if node.place is not name else name.name
            self.fail('E0314', node.span, 'move is only for an array without a length or a structure that owns one, '
                      f'but {what} has the type {ty}')
        elif node.place is not name:
            self.fail('E0314', node.span, f'{name.name} owns this, so it cannot be given away without {name.name}')
        elif not binding.owner:
            hint = binding.lender and ('put the value in a variable and write match move to take it' if binding.lender == NAMELESS else
                                       'write match move to take it')
            self.fail('E0314', node.span, f'{name.name} belongs to {binding.lender or "the caller"}, so it cannot be given away',
                      (binding.span, hint or 'write move before it to take the array for good'))
        elif self.unlooked(binding, node.span, 'be given away'):
            self.gone[binding.span] = name.name, node.span
        return ty

    def in_use(self, place, node):
        """Check that an expression does not give away the array that a place in use before it is in.

        A function that is lent a structure can give it another array, which frees the old one.
        """
        name, array = ast.root(place), _in_array(place)
        for marked in _marked(node) if name and name.binding else ():
            given = isinstance(marked, ast.Move)
            lent = array and not given and name.binding.ty in self.owned_parts
            if (given or lent) and ast.root(marked).binding is name.binding:
                self.fail('E0308', marked.span, f'{name.name} is {"given away" if given else "lent"} here while a part of it is used',
                          (name.span, 'used here'))
                return

    def indexed(self, ty, span, index):
        """Check an index into a value of some type and return the type of the element."""
        element, array = element_of(ty), split_array(ty)
        if ty and not element:
            self.fail('E0300', span, f'expected an array, found {ty}')
        self.require(index, 'i64')
        if array and isinstance(index, ast.Int) and not 0 <= index.value < array[0]:
            self.fail('E0305', index.span, f'index {index.value} is outside an array of {array[0]}')
        elif element and isinstance(index, ast.Int) and index.value < 0:
            self.fail('E0305', index.span, f'index {index.value} is outside every array')
        return element

    def assign(self, binding, span, what='assign to'):
        """Check that a binding can be changed."""
        if binding and not binding.mutable:
            binding.mutable = True  # One missing mut is one error.
            if binding.owning and binding.field:
                hint = (f'it belongs to {binding.lender}, which a match without move cannot change' if binding.lender else
                        'move it to a let mut binding')
            elif not binding.param:
                hint = 'copy it to a let mut binding' if binding.field else 'declare it with let mut to allow assignment'
            elif binding.taken:
                hint = 'a parameter cannot change, move it to a let mut binding'
            elif is_composite(binding.ty):
                hint = 'write mut before it to change the variable of the caller'
            else:
                hint = 'a parameter cannot change, copy it to a let mut binding'
            self.fail('E0302', span, f'cannot {what} immutable binding {binding.name}', (binding.span, hint))
        else:
            self.unlooked(binding, span, 'change')

    def place(self, node, what='assign to'):
        """The type of the part that is assigned or lent, after checking that it can be."""
        ty, root = self.expression(node), ast.root(node)
        if ty and isinstance(node, ast.Field) and element_of(node.base.ty):
            self.fail('E0302', node.name_span, 'the length of an array cannot change')
            return None
        if isinstance(node, ast.Field) and node.case is not None:
            self.fail('E0302', node.span, f'{root.name}.{node.name} is a case, which cannot change')
            return None
        text = ty and _in_text(node)
        if text:
            self.fail('E0302', text.name_span, 'the bytes of a str cannot change, write new before it to make a copy that can')
            return None
        self.assign(root.binding, root.span, what)
        return ty

    def block(self, block):
        """Return whether every path through the block returns."""
        self.scopes.append({})
        returned = reported = False
        for statement in block.statements:
            if returned and not reported:
                reported = True
                self.fail('E0304', statement.span, 'unreachable statement')
            returned = self.statement(statement) or returned
        for binding in self.scopes.pop().values():
            self.gone.pop(binding.span, None)
        return returned

    def statement(self, node):
        if isinstance(node, ast.Let):
            if node.type:
                ty = self.annotation(node.type)
                self.require(node.value, ty)
            else:
                ty = self.value(node.value)
            self.owned(node.value, ty)
            node.binding = self.declare(node.name, ty, node.mutable, node.name_span)
        elif isinstance(node, ast.Assign):
            binding = node.binding = self.resolve(node.name, node.name_span)
            if binding and any_length(binding.ty) and not binding.owner and not binding.lender:
                self.fail('E0311', node.name_span, f'{node.name} belongs to the caller, so only its elements can be assigned')
                self.expression(node.value)
            else:
                self.assign(binding, node.name_span)
                self.require(node.value, binding and binding.ty)
                if binding:
                    self.owned(node.value, binding.ty)
                    self.gone.pop(binding.span, None)
        elif isinstance(node, ast.AssignPlace):
            ty = self.place(node.place)
            self.require(node.value, ty)
            self.owned(node.value, ty)
            self.in_use(node.place, node.value)
        elif isinstance(node, ast.Print):
            ty = self.value(node.value)
            if is_composite(ty) or is_enum(ty):
                self.fail('E0300', node.value.span, f'print takes a number, bool or str, found {ty}')
        elif isinstance(node, ast.CallStatement):
            self.expression(node.call)
        elif isinstance(node, ast.If):
            self.require(node.condition, 'bool')
            before = dict(self.gone)
            then = self.block(node.then)
            gone, self.gone = {} if then else self.gone, before
            other = node.otherwise is not None and self.block(node.otherwise)
            # What one branch gives away is freed at the end of the other, so it is gone after both.
            self.gone = {**gone, **({} if other else self.gone)}
            return then and other
        elif isinstance(node, ast.Match):
            return self.match(node)
        elif isinstance(node, ast.While):
            before = set(self.gone)
            self.require(node.condition, 'bool')
            after = dict(self.gone)
            if not self.block(node.body):
                for declared, (name, where) in self.gone.items():
                    if declared not in before:
                        self.fail('E0314', where, f'{name} is given away in a loop, so the next round would not have it',
                                  (declared, 'declared outside the loop'))
            self.gone = after
        elif isinstance(node, ast.Return):
            result = self.result(self.function)
            if node.value is None:
                if result not in (UNIT, None):
                    self.fail('E0300', node.span, f'expected a {result} return value')
            elif result != UNIT:
                self.require(node.value, result)
                self.owned(node.value, result, returned=True)
            else:
                if not self.value_returned:
                    self.value_returned = True
                    self.fail('E0300', node.value.span, f'{self.function.name} does not return a value')
                self.expression(node.value)
            return True
        return False

    def match(self, node):
        ty = self.value(node.value)
        enum = self.names[ty[len(ENUM):]] if is_enum(ty) else self.names.get(ty) if ty else None
        enum = enum if isinstance(enum, ast.Enum) else None
        if ty and not enum:
            self.fail('E0300', node.value.span, f'match takes a value of an enumeration, found {ty}')
        if enum:
            self.cases(node, enum)
        root = ast.root(node.value)
        lender = None if isinstance(node.value, ast.Move) else root.name if root else NAMELESS
        # As in an if, what one block gives away is gone after all of them.
        before, gone, returned = self.gone, {}, True
        blocks = [(arm, arm.body) for arm in node.arms] + ([(None, node.otherwise)] if node.otherwise else [])
        for arm, block in blocks:
            self.gone, looked = dict(before), self.looked
            self.scopes.append({})
            if arm:
                self.taken(arm, enum, lender)
            if lender and root and root.binding and arm and any(part.binding.owning for part in arm.parts):
                hint = f', and match move {root.name} would take it' if root is node.value and root.binding.owner else ''
                self.looked = {root.binding.span: (arm.name_span, hint), **looked}
            stays = not self.block(block)
            self.looked = looked
            for binding in self.scopes.pop().values():
                self.gone.pop(binding.span, None)
            if stays:
                returned = False
                gone.update(self.gone)
        self.gone = gone if blocks else before
        return returned and bool(blocks)

    def cases(self, node, enum):
        """Find the case of each block, and check that every case has one."""
        seen, wrong = {}, False
        for arm in node.arms:
            arm.case = self.case(enum, arm.name, arm.name_span)
            if arm.case is None:
                wrong = True
            elif arm.name in seen:
                self.fail('E0304', arm.name_span, f'{arm.name} was handled before, so this never runs', (seen[arm.name], 'handled here'))
            seen.setdefault(arm.name, arm.name_span)
        missing = [name for name in enum.numbers if name not in seen]
        # A wrong name is probably the missing one.
        if missing and not node.otherwise and not wrong:
            self.fail('E0210', node.value.span, f'this match of {enum.name} also needs {", ".join(missing)}, or else',
                      (enum.name_span, 'defined here'))
        elif node.otherwise and not missing:
            self.fail('E0304', node.otherwise.span, 'every case is handled, so this else never runs')

    def taken(self, arm, enum, lender):
        """Declare the fields of a case that a block gets, and check that they are all there.

        What owns an array stays where it is if there is a lender, and the block owns it otherwise.
        """
        case = enum.cases[arm.case] if enum and arm.case is not None else None
        if case and arm.parts and not case.fields:
            self.fail('E0207', arm.parts[0].span, f'{case.name} has no fields', (case.span, 'defined here'))
            case = None
        wrong = False
        for part in arm.parts:
            if case and part.name not in case.types:
                wrong = True
                self.fail('E0207', part.span, f'{case.name} has no field {part.name}', (case.span, 'defined here'))
            part.binding = self.declare(part.name, case and case.types.get(part.name), False, part.span)
            part.binding.field = True
            if part.binding.owning:
                part.binding.lender = lender
        missing = [name for name in case.types if all(part.name != name for part in arm.parts)] if case else []
        # A wrong name is probably the missing one.
        if missing and not wrong:
            self.fail('E0301', arm.name_span, f'{case.name} also has {", ".join(missing)}, write {case.name}({", ".join(case.types)})',
                      (case.span, 'defined here'))

    def case(self, enum, name, span):
        """The number of the case with a name, or None after reporting that there is none."""
        if name not in enum.numbers:
            near = modules.nearest(name, enum.numbers)
            self.fail('E0207', span, f'{enum.name} has no case {name}' + (f', did you mean {near}?' if near else ''),
                      (enum.name_span, 'defined here'))
        return enum.numbers.get(name)

    def expression(self, node):
        node.ty = self.infer(node)
        return node.ty

    def infer(self, node):
        if isinstance(node, ast.Int):
            return 'i64'
        if isinstance(node, ast.Float):
            return 'f64'
        if isinstance(node, ast.Bool):
            return 'bool'
        if isinstance(node, ast.Str):
            return 'str'
        if isinstance(node, ast.Name):
            node.binding = self.resolve(node.name, node.span)
            self.used(node)
            return node.binding and node.binding.ty
        if isinstance(node, ast.Unary):
            if node.op == '!':
                self.require(node.operand, 'bool')
                return 'bool'
            return 'f64' if self.require(node.operand, 'i64', 'f64') == 'f64' else 'i64'
        if isinstance(node, ast.Call):
            return self.call(node)
        if isinstance(node, ast.Lend):
            return self.place(node.place, 'lend')
        if isinstance(node, ast.Move):
            return self.give(node)
        if isinstance(node, ast.New):
            return self.new(node)
        if isinstance(node, ast.Make):
            return self.make(node)
        if isinstance(node, ast.Array):
            ty = None
            for item in node.items:
                # The first element whose type is known decides for the others.
                if ty is None:
                    ty = self.kept(item)
                else:
                    self.require(item, ty)
            return self.fits(array_of(len(node.items), ty), node.span)
        if isinstance(node, ast.Fill):
            return self.fits(array_of(node.length, self.kept(node.value)), node.span)
        if isinstance(node, ast.Index):
            ty = self.indexed(self.expression(node.base), node.base.span, node.index)
            self.in_use(node, node.index)
            return ty
        if isinstance(node, ast.Field):
            if node.owner in self.names and self.lookup(node.base.name) is None:
                enum = self.names[node.owner]
                if enum is None:
                    return None
                if isinstance(enum, ast.Enum):
                    node.case = self.case(enum, node.name, node.name_span)
                    if node.case is None:
                        return None
                    if enum.cases[node.case].fields:
                        self.fail('E0301', node.span, f'{node.name} has fields, write {_example(enum.cases[node.case], enum)}',
                                  (enum.cases[node.case].span, 'defined here'))
                    return self.outcome(enum)
            ty = self.expression(node.base)
            if ty == 'str':
                if node.name == 'bytes':
                    return '[u8]'
                self.fail('E0207', node.name_span, f'a str has no field {node.name}, only bytes')
            elif ty and not is_composite(ty):
                self.fail('E0300', node.base.span, f'expected an array or a structure, found {ty}')
            elif ty == FILE:
                self.fail('E0207', node.name_span, 'a File has no fields')
            elif element_of(ty):
                if node.name == 'len':
                    return 'i64'
                self.fail('E0207', node.name_span, f'an array has no field {node.name}, only len')
            elif ty and isinstance(self.names[ty], ast.Enum):
                self.fail('E0207', node.name_span, 'the fields of a case are only reachable in a match', (self.names[ty].name_span, 'defined here'))
            elif ty:
                return self.field(self.names[ty], node)
            return None
        if node.op in ('==', '!='):
            ty = self.expression(node.left)
            if ty not in (*CONVERSIONS, 'bool', None) and not is_enum(ty):
                fields = isinstance(self.names.get(ty), ast.Enum)
                self.fail('E0300', node.left.span, f'{ty} has cases with fields, so it cannot be compared, use match' if fields else
                          f'{node.op} compares numbers or bool, found {ty}')
                ty = None
            self.require(node.right, ty)
            return 'bool'
        left = self.expression(node.left)
        operand = 'bool' if node.op in ('&&', '||') else 'i64'
        if left in ('u8', 'f64') and node.op in ('<', '<=', '>', '>=') or left == 'f64' and node.op in ('+', '-', '*', '/'):
            operand = left
        if left not in (operand, None):
            self.mismatch(node.left, operand, left)
        before = dict(self.gone)
        self.require(node.right, operand, left)
        if node.op in ('&&', '||'):
            for declared, (name, where) in self.gone.items():
                if declared not in before.keys():
                    self.fail('E0314', where, f'{name} cannot be given away after {node.op}, because that part does not always run')
            self.gone = {declared: gone for declared, gone in self.gone.items() if declared in before}
        return operand if node.op in ('+', '-', '*', '/', '%') else 'bool'

    def new(self, node):
        if node.length is not None:
            self.require(node.length, 'i64')
            return self.unsized(self.kept(node.value), node.span)
        ty = self.expression(node.value)
        if ty and not element_of(ty):
            self.fail('E0300', node.value.span, f'new makes an array, found {ty}')
        return self.unsized(element_of(ty), node.span)

    def convert(self, node):
        """Check a call with one value: u8(n), f64(n), i64(b), i64(x), sqrt(x), stop(status) or expect(condition)."""
        for arg in node.args[:1]:
            self.require(arg, *(CONVERSIONS.get(node.name) or BUILT_IN[node.name][:1]))
            if isinstance(arg, ast.Lend):
                self.fail('E0307', arg.span, f'{node.name} does not change this argument, remove mut')
            elif node.name == 'u8' and isinstance(arg, ast.Int) and not 0 <= arg.value <= 255:
                self.fail('E0310', arg.span, f'{arg.value} does not fit in u8, which goes from 0 to 255')
        if len(node.args) != 1:
            self.fail('E0301', node.name_span, f'{node.name} takes one value, found {len(node.args)}')
            for arg in node.args[1:]:
                self.expression(arg)
        return BUILT_IN[node.name][1] if node.name in BUILT_IN else node.name

    def call(self, node):
        if node.name in CONVERSIONS or node.name in BUILT_IN:
            return self.convert(node)
        found = len(node.args)
        params, modes = [None] * found, []
        function = None if node.name == FILE or node.name in SYSTEM else self.declared(node, 'function')
        result = self.outcome(function)
        if node.name == FILE:
            result = self.made(node)
        elif node.name in SYSTEM:
            wanted, result = SYSTEM[node.name]
            if len(wanted) == found:
                params, modes = [ty for ty, _ in wanted], [mode for _, mode in wanted]
            else:
                self.fail('E0301', node.name_span, f'{node.name} takes {len(wanted)} arguments, found {found}')
        elif isinstance(function, ast.Struct):
            self.fail('E0301', node.name_span, f'{node.name} is a structure, write {_example(function)}',
                      (function.name_span, 'defined here'))
        elif isinstance(function, ast.Enum):
            self.not_made(node, function)
        elif function is None:
            pass
        elif isinstance(function, ast.Function) and function.test and not self.function.test:
            self.fail('E0209', node.name_span, f'{node.name} is a test, so only a test can call it', (function.name_span, 'defined here'))
        elif len(function.params) != found:
            self.fail('E0301', node.name_span, f'{node.name} takes {len(function.params)} arguments, found {found}',
                      (function.name_span, 'defined here'))
        else:
            params = [param.type.ty for param in function.params]
            modes = ['move' if param.taken else 'mut' if param.mutable else '' for param in function.params]
        for at, (arg, ty) in enumerate(zip(node.args, params)):
            self.require(arg, ty, looks=bool(modes) and modes[at] != 'move')
        for arg, wanted in zip(node.args, modes):
            written = 'mut' if isinstance(arg, ast.Lend) else 'move' if isinstance(arg, ast.Move) else ''
            if written == wanted:
                continue
            if written == 'move':
                # Nothing was given away, so later uses are fine.
                name = ast.root(arg)
                self.gone.pop(name.binding and name.binding.span, None)
            if wanted == 'move':
                if written or isinstance(arg, ast.Name) and arg.binding and arg.binding.owner:
                    self.fail('E0307', arg.span, f'{node.name} takes this argument for good, write move '
                              + ('instead of mut' if written else 'before it'))
                else:
                    self.owned(arg, arg.ty)
            elif wanted:
                self.fail('E0307', arg.span, f'{node.name} changes this argument, ' + (
                    'write mut instead of move' if written else 'write mut before it' if ast.root(arg) else 'so it needs a variable'))
            else:
                does = 'change this argument' if written == 'mut' else 'take this argument for good'
                self.fail('E0307', arg.span, f'{node.name} does not {does}, remove {written}')
        if modes:
            self.alone(node.args)
        return result

    def made(self, node):
        """Report that a program makes a File itself."""
        self.fail('E0301', node.name_span, 'a File comes from open, create, input, output or errors')
        return FILE

    def not_made(self, node, enum):
        self.fail('E0301', node.name_span, f'{node.name} is an enumeration, write {_example(enum.cases[0], enum)}',
                  (enum.name_span, 'defined here'))

    def alone(self, args):
        """Check that nothing else in a call refers to a variable that an argument lends or gives away.

        Then a function never has two names for something it can change, and none for something that is freed.
        """
        lent = [(at, node) for at, arg in enumerate(args) for node in _marked(arg)]
        if not lent:
            return
        used = {}
        for at, arg in enumerate(args):
            name = ast.root(arg)
            if name and name.binding and (isinstance(arg, ast.Lend) or is_composite(arg.ty)):
                used.setdefault(name.binding, []).append((at, name, isinstance(arg, ast.Move)))
        for at, node in lent:
            name, given = ast.root(node), isinstance(node, ast.Move)
            # A use after the array was given away has its own error.
            other = next((other for n, other, gives in used.get(name.binding, ())
                          if n != at and not (given if at < n else gives)), None)
            if other:
                # One error for a call, because each use conflicts with the others.
                self.fail('E0308', node.span, f'{name.name} is {"given away" if given else "lent"} here and used by another argument',
                          (other.span, 'also used here'))
                return

    def declared(self, node, kind):
        """The structure or function behind a call, or None if it is not known."""
        if node.name not in self.names and node.name not in self.not_declared:
            self.not_declared.add(node.name)
            self.fail('E0202', node.name_span, f'unknown {kind} {node.name}')
        return self.names.get(node.name)

    def outcome(self, item):
        """The type of what a function gives, or of a new structure."""
        if isinstance(item, ast.Enum):
            return item.name if item.composite else ENUM + item.name
        return item.name if isinstance(item, ast.Struct) else item and self.result(item)

    def field(self, struct, node):
        """The type of a field that an expression names."""
        if node.name not in struct.types:
            self.fail('E0207', node.name_span, f'{struct.name} has no field {node.name}',
                      (struct.name_span, 'defined here'))
        return struct.types.get(node.name)

    def make(self, node):
        if node.name == FILE or node.name in SYSTEM or node.name in BUILT_IN:
            if node.name == FILE:
                result = self.made(node)
            else:
                result = (SYSTEM.get(node.name) or BUILT_IN[node.name])[1]
                self.fail('E0301', node.name_span, f'{node.name} is a function, its arguments have no names')
            for init in node.fields:
                self.expression(init.value)
            return result
        if node.case is not None:
            return self.chosen(node)
        struct = self.declared(node, 'structure')
        if isinstance(struct, (ast.Function, ast.Extern)):
            self.fail('E0301', node.name_span, f'{node.name} is a function, its arguments have no names',
                      (struct.name_span, 'defined here'))
        if isinstance(struct, ast.Enum):
            self.not_made(node, struct)
        if not isinstance(struct, ast.Struct):
            for init in node.fields:
                self.expression(init.value)
            return self.outcome(struct)
        self.given(node, struct, struct.name, struct.name_span)
        return struct.name

    def chosen(self, node):
        """The type of a value of a case with fields, as in Found.at(place: 1)."""
        # A variable comes before an enumeration, as in State.start.
        variable = self.lookup(modules.plain(node.name))
        enum = None if variable else self.declared(node, 'enumeration')
        case = None
        if variable:
            self.fail('E0300', node.name_span, f'{variable.name} is a variable, and only an enumeration has cases', (variable.span, 'first bound here'))
        elif isinstance(enum, ast.Enum):
            node.number = self.case(enum, node.case, node.case_span)
            case = enum.cases[node.number] if node.number is not None else None
        elif enum:
            what = f'a structure, write {_example(enum)}' if isinstance(enum, ast.Struct) else 'a function, and only an enumeration has cases'
            self.fail('E0301', node.name_span, f'{node.name} is {what}', (enum.name_span, 'defined here'))
        if case and not case.fields:
            self.fail('E0301', node.case_span, f'{case.name} has no fields, write {node.name}.{case.name}', (case.span, 'defined here'))
        if case and case.fields:
            self.given(node, case, case.name, case.span)
        else:
            for init in node.fields:
                self.expression(init.value)
        return self.outcome(enum) if case else None

    def given(self, node, struct, name, span):
        """Check the values for the fields of a new structure or of a case."""
        given, wrong = {}, False
        for init in node.fields:
            wrong = wrong or init.name in given or init.name not in struct.types
            if init.name in given:
                self.fail('E0301', init.name_span, f'{init.name} is given twice', (given[init.name], 'first given here'))
            given.setdefault(init.name, init.name_span)
            if init.name not in struct.types:
                self.fail('E0207', init.name_span, f'{name} has no field {init.name}', (span, 'defined here'))
            ty = struct.types.get(init.name)
            self.require(init.value, ty)
            self.owned(init.value, ty)
        missing = [name for name in struct.types if name not in given]
        # A wrong name is probably the missing one.
        if missing and not wrong:
            self.fail('E0301', node.case_span or node.name_span, f'{name} also needs {", ".join(missing)}', (span, 'defined here'))


def _fields(item):
    """The fields of a structure or of all cases, each with the structure or case that has its type."""
    return [(holder, field) for holder in (item.cases if isinstance(item, ast.Enum) else [item]) for field in holder.fields]


def _inside_array(element):
    """Why there is no array of these."""
    what = f'{element} owns an array, so it' if element[0] != '[' else 'an array without a length'
    return f'{what} cannot be inside another array yet'


def _in_array(node):
    """Whether a place is inside an array of any length."""
    while isinstance(node, (ast.Index, ast.Field)):
        if isinstance(node, ast.Index) and any_length(node.base.ty):
            return True
        node = node.base
    return False


def _in_text(node):
    """The Field that names the bytes of a str, if a place is that or a part of it."""
    while isinstance(node, (ast.Index, ast.Field)):
        if isinstance(node, ast.Field) and node.base.ty == 'str':
            return node
        node = node.base
    return None


def _marked(node):
    """All that an expression lends or gives away, from left to right."""
    found = [node] if isinstance(node, (ast.Lend, ast.Move)) else []
    for part in ast.children(node):
        found += _marked(part)
    return found


def _name_span(declaration):
    """Where the name of a parameter or field is."""
    return Span(declaration.span.start, declaration.span.start + len(declaration.name))


def _example(item, enum=None):
    """How a structure or a case is written."""
    name = f'{enum.name}.{item.name}' if enum else item.name
    more = ', ...' if len(item.fields) > 1 else ''
    return f'{name}({item.fields[0].name}: ...{more})' if item.fields else name

