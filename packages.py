"""Copies packages into a program, and compares them with what was recorded.

A package is a folder of Mend files, on this computer or in a Git repository. mendlang add copies it to packages/NAME in
the current folder and writes to packages.json where it came from, a checksum, and the effects of its public functions.
Nothing in a package runs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import sys
from pathlib import Path

from compiler import anvil, checker, effects, parsing, syntax
from compiler.lexer import KEYWORDS
from compiler.modules import plain
from compiler.source import PACKAGES, SYSTEM, Diagnostic, Source, _read, in_library
import repositories

RECORD, SCHEMA = Path('packages.json'), 'mend-packages/0'
NAME = re.compile('[a-z][a-z0-9_]*')
# Copied too, if they are at the top of the package: whoever has the code should have its licence.
PAPERS = re.compile('(LICEN[CS]E|COPYING|NOTICE|README)([.-].*)?', re.IGNORECASE)


# What an import can write.
PART = re.compile('[A-Za-z0-9_][A-Za-z0-9_+.-]*')


def belongs(path):
    """Whether a file is part of a package, from its path in the folder. Hidden ones and other packages are not."""
    *folders, name = parts = path.split('/')
    if any(part.startswith('.') for part in parts) or folders and folders[0] == PACKAGES:
        return False
    return name.endswith('.mend') or not folders and bool(PAPERS.fullmatch(name))


def check_names(files):
    """A package has to be the same on every computer, and its files stay in its folder."""
    seen = {}
    for path in files:
        if not all(PART.fullmatch(part) for part in path.split('/')):
            shown = ''.join(letter if letter.isprintable() else '?' for letter in path)
            raise ValueError(f'{shown} has a name that cannot be imported')
        # Folders count too: a/x.mend and A/y.mend are in one folder on some systems and in two on others.
        parts = path.split('/')
        for end in range(1, len(parts) + 1):
            part = '/'.join(parts[:end])
            if seen.setdefault(part.lower(), part) != part:
                raise ValueError(f'{seen[part.lower()]} and {part} differ only in upper and lower case, which some systems ignore')


def contents(folder):
    """The files of a package by their path in it, with their bytes. Others in the folder do not belong to it."""
    found = {}
    for place, folders, names in os.walk(folder):
        folders[:] = sorted(name for name in folders if not name.startswith('.'))
        for name in sorted(names):
            path = Path(place) / name
            if belongs(path.relative_to(folder).as_posix()):
                if path.is_symlink():
                    raise ValueError(f'{path} is a link, and a package has only files of its own')
                found[path.relative_to(folder).as_posix()] = path.read_bytes()
    return found


def checksum(files):
    """Of all names and bytes. The sizes keep two different packages from looking the same."""
    whole = hashlib.sha256()
    for name in sorted(files):
        whole.update(f'{len(name.encode())} {name} {len(files[name])}\n'.encode() + files[name])
    return whole.hexdigest()


class Package:
    """What a package offers. The files that are given stand for packages, so that nothing has to be written first."""

    def __init__(self, name, given, library):
        self.name = name

        def read(folder, path):
            whole = Path(os.path.abspath(Path(folder) / path))
            for other, files in given.items():
                inside = Path.cwd() / PACKAGES / other
                if inside in whole.parents:
                    return files.get(whole.relative_to(inside).as_posix())
            return _read(folder, path)

        main = f'{name}.mend'
        tree = parsing.parse(Source(str(Path(PACKAGES) / name / main), given[name][main], read, library))
        source = tree.source
        for item in tree.imports:
            number = source.number(item.span.start)
            if in_library(item.path) and item.path != SYSTEM and source.target(number, item.path) is None and not source.clash(number, item.path):
                raise ValueError(f'{name} needs {item.path}, which is not in the library or in packages. '
                                 f'Add it first: mendlang add {item.path} PLACE')

        def file(item):
            """The file that declares it, or None if that is not one of this package."""
            found = source.file(item.span.start)
            return found.name if not found.start or found.name.endswith('.mend') and not found.name.startswith(PACKAGES + '/') else None

        for item in tree.externs:
            if file(item):
                raise ValueError(f'a package cannot call C, and {file(item)} declares {item.name}')
        for item in tree.functions:
            if file(item) and item.name == 'main':
                raise ValueError(f'a package has no main, and {file(item)} has one')
        public = [item.name for item in tree.structs + tree.enums + tree.functions if item.public and file(item) == main]
        if not public:
            raise ValueError(f'{main} has no pub fn, pub struct or pub enum, so nobody could use it')
        module = anvil.to_module(checker.check(tree, library=True))
        summary = effects.summarize(module)
        self.source = source
        self.effects = {name: summary[name] for name in public if name in summary}
        self.types = self._types(tree, {item.name: item for item in tree.structs + tree.enums if file(item)})

    @staticmethod
    def _types(tree, declared):
        """What a program can see: the types of the public functions, and the structures and enumerations of the package that they lead to."""
        found, waiting = {}, []

        def show(node):
            if isinstance(node, syntax.ArrayType):
                return '[' + (f'{node.length} of ' if node.length is not None else '') + show(node.element) + ']'
            waiting.append(node.name)
            return plain(node.name)

        def param(item):
            return ('mut ' if item.mutable else 'move ' if item.taken else '') + show(item.type)

        for item in tree.functions:
            if item.public and item.name == plain(item.name):
                found[item.name] = f'fn({", ".join(map(param, item.params))})' + (f' -> {show(item.result)}' if item.result else '')
        waiting += [name for name, item in declared.items() if item.public and name == plain(name)]
        seen = set()
        while waiting:
            name = waiting.pop(0)
            if name in declared and name not in seen:
                seen.add(name)
                item = declared[name]
                fields = lambda holder: ', '.join(f'{field.name}: {show(field.type)}' for field in holder.fields)  # noqa: E731
                parts = [fields(item)] if isinstance(item, syntax.Struct) else [case.name + (f'({fields(case)})' if case.fields else '') for case in item.cases]
                found[plain(name)] = f'{"struct" if isinstance(item, syntax.Struct) else "enum"} {{ {", ".join(parts)} }}'
        return found

    def more(self, before, than):
        """Lines about the functions that can do more than they could, or none."""
        lines = []
        for name, now in self.effects.items():
            added = [effect for effect in now if effect not in before.get(name, now)]
            if added:
                *_, last = effects.path(now[added[0]])
                at = last.item.span.start
                line = self.source.text[at:].split('\n', 1)[0].strip()
                lines.append(f'  {name}: {", ".join(added)}, in {self.source.file(at).name}:{self.source.position(at)[0]}: {line}')
        many = len(lines) != 1
        return [f'{self.name}: {len(lines)} function{"s" * many} can do more than {than}', *lines] if lines else []

    def recorded(self):
        return {name: list(found) for name, found in self.effects.items()}


def load():
    """The packages that were recorded. An empty record if there is none."""
    if not RECORD.exists():
        return {}
    try:
        record = json.loads(RECORD.read_text(encoding='utf8'))
        if record['schema'] != SCHEMA:
            raise ValueError(f'has the schema {record["schema"]}, and this version of Mend knows only {SCHEMA}')
        for name, entry in record['packages'].items():
            effects_of = entry['effects']
            if not (NAME.fullmatch(name) and isinstance(entry['from'], str) and isinstance(entry['sha256'], str)
                    and all(isinstance(entry.get(key, ''), str) for key in ('commit', 'folder'))
                    and all(isinstance(found, list) for found in effects_of.values())):
                raise ValueError(f'has an entry for {name} that mendlang did not write')
        return record['packages']
    except (KeyError, TypeError, AttributeError):
        raise ValueError(f'{RECORD} was not written by mendlang') from None
    except ValueError as error:
        raise ValueError(f'{RECORD} {error}' if str(error).startswith('has ') else f'{RECORD} is not JSON: {error}') from None


def save(packages):
    """Write the record in one step, so that no half of it can stay."""
    partial = RECORD.with_name(f'.{RECORD.name}.{os.getpid()}')
    partial.write_text(json.dumps({'schema': SCHEMA, 'packages': dict(sorted(packages.items()))}, indent=2) + '\n', encoding='utf8')
    os.replace(partial, RECORD)


def from_folder(folder, copy):
    """The files, how the folder is written in the record, and the words for people and for the command."""
    shown = Path(os.path.relpath(folder)).as_posix()     # a record with a full path would tell the name of a user
    if not folder.is_dir():
        raise ValueError(f'there is no folder {shown}')
    if copy.is_dir() and copy.samefile(folder):
        raise ValueError(f'{shown} is the copy itself')
    return contents(folder), {'from': shown}, shown, []


def from_repository(address, at, inside):
    repositories.check_address(address)
    files, commit = repositories.fetch(address, at, inside, belongs)
    inside = inside.rstrip('/') if inside else None
    origin = {'from': address, **({'folder': inside} if inside else {}), 'commit': commit}
    shown = address + (f', folder {inside}' if inside else '') + f', commit {commit[:12]}'
    # With the commit, so that what somebody accepts is what this looked at.
    return files, origin, shown, ['--at', commit, *(['--folder', inside] if inside else [])]


def add(name, place, accept, library, at=None, inside=None):
    if not NAME.fullmatch(name):
        raise ValueError(f'a package has a name of lower-case letters, digits and _, found {name}')
    if name in KEYWORDS:
        raise ValueError(f'{name} is a word of the language, choose another name')
    if name == SYSTEM or (library / f'{name}.mend').exists():
        raise ValueError(f'{name} is a name of the library, choose another one')
    copy, remote = Path(PACKAGES) / name, repositories.is_address(place)
    if not remote and (at or inside):
        raise ValueError('--at and --folder are only for an address')
    packages, there = load(), contents(copy)
    files, origin, shown, options = from_repository(place, at, inside) if remote else from_folder(Path(place), copy)
    check_names(files)
    if f'{name}.mend' not in files:
        raise ValueError(f'{shown} has no {name}.mend')
    entry = packages.get(name)
    package = Package(name, {name: files}, library)
    before = entry['effects'] if entry else {}
    reasons = package.more(before, 'before')
    if entry and checksum(there) != entry['sha256']:
        reasons.append(f'{name}: the copy is not as it was added, and those changes would be lost')
    elif there and not entry and there != files:
        reasons.append(f'{name}: the copy was not made by mendlang add, and it differs')
    elif entry:
        reasons += changed_types(name, there, package, library)
    # What the others do can change with this one.
    changed = {name: {**origin, 'sha256': checksum(files), 'effects': package.recorded()}}
    for other in sorted(set(packages) - {name}):
        given = contents(Path(PACKAGES) / other)
        if f'{other}.mend' in given:
            try:
                found = Package(other, {name: files, other: given}, library)
            except (Diagnostic, ValueError) as error:
                # Accepted if both need a new version. One of them has to be first.
                reasons += [f'{other}: does not work with this {name}', error.render() if isinstance(error, Diagnostic) else str(error)]
                continue
            reasons += found.more(packages[other]['effects'], 'before')
            changed[other] = {**packages[other], 'effects': found.recorded()}
    if reasons and not accept:
        print('\n'.join(reasons), file=sys.stderr)
        command = shlex.join(['mendlang', 'add', '--accept', *options, name, origin['from']])
        print(f'Nothing was changed. To accept this: {command}', file=sys.stderr)
        return 1
    if files == there and packages == {**packages, **changed}:
        print(f'{name}: nothing new in {shown}')
        return 0
    for path in sorted(set(there) - set(files)):
        (copy / path).unlink()
    for path, data in files.items():
        (copy / path).parent.mkdir(parents=True, exist_ok=True)
        (copy / path).write_bytes(data)
    save({**packages, **changed})
    print(f'{name}: {"updated" if entry else "added"} {len(files)} file{"s" * (len(files) != 1)} from {shown}')
    for function, now in package.recorded().items():
        less = [effect for effect in before.get(function, ()) if effect not in now]
        print(f'  {function}: ' + (', '.join(now) or 'none') + (f', no longer {" or ".join(less)}' if less else '')
              + (', new' if entry and function not in before else ''))
    return 0


def changed_types(name, there, package, library):
    """Why programs that use the copy may not build with the new version."""
    try:
        types = Package(name, {name: there}, library).types
    except (Diagnostic, ValueError):
        return [f'{name}: this version of Mend rejects the copy, so its types cannot be compared']
    lines = [f'  {item} is ' + (f'now {package.types[item]}, was {was}' if item in package.types else 'gone')
             for item, was in types.items() if package.types.get(item) != was]
    return [f'{name}: programs that use this may not build any more', *lines] if lines else []


def check(library):
    """Compare every copy with the record. This is for the tests of a program."""
    packages, problems = load(), []
    folders = {path.name for path in Path(PACKAGES).iterdir() if path.is_dir() and not path.name.startswith('.')} if Path(PACKAGES).is_dir() else set()
    if not packages and not folders:
        raise ValueError('this folder has no packages')
    for name in sorted({*packages, *folders}):
        files = contents(Path(PACKAGES) / name)
        if name not in packages:
            found = [f'{name}: not in {RECORD}. Add it with mendlang add {name} PLACE']
        elif not files:
            found = [f'{name}: the copy is gone']
        elif checksum(files) != packages[name]['sha256']:
            found = [f'{name}: the copy is not as it was added']
        else:
            try:
                found = Package(name, {name: files}, library).more(packages[name]['effects'], 'recorded')
            except Diagnostic as error:
                found = [error.render()]
            except ValueError as error:
                found = [str(error)]
        problems += found
        if not found:
            print(f'{name} is as recorded')
    if problems:
        print('\n'.join(problems), file=sys.stderr)
    return 1 if problems else 0


def main(words, library):
    parser = argparse.ArgumentParser(prog='mendlang ' + words[0], allow_abbrev=False)
    if words[0] == 'add':
        parser.description = 'Copy a package to packages/NAME in this folder, or update the copy.'
        parser.add_argument('--accept', action='store_true', help='also if a function can do more than before, or something would break or be lost')
        parser.add_argument('--at', metavar='COMMIT', help='for an address: a commit, tag or branch, defaults to the newest commit')
        parser.add_argument('--folder', metavar='FOLDER', help='for an address: where the package is in the repository, defaults to all of it')
        parser.add_argument('name', metavar='NAME', help='what programs write after from')
        parser.add_argument('place', metavar='PLACE', help='a folder with NAME.mend and the other files, or the address of a Git repository')
    else:
        parser.description = 'Check that every package in this folder is as mendlang add recorded it.'
    args = parser.parse_args(words[1:])
    try:
        return add(args.name, args.place, args.accept, library, args.at, args.folder) if words[0] == 'add' else check(library)
    except Diagnostic as error:
        print(error.render(), file=sys.stderr)
    except OSError as error:
        print(f'mendlang: {error.filename}: {error.strerror}', file=sys.stderr)
    except ValueError as error:
        print(f'mendlang: {error}', file=sys.stderr)
    return 1
