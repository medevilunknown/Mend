"""Reads one folder of a Git repository, for mendlang add.

Nobody has read the repository yet, so none of it may run and none of it may choose where files go. It is never checked
out: git fetches a single commit into a folder of its own, and the files are read from its store. So hooks, filters,
submodules and links in it have no effect.
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile

WITH_SCHEME = re.compile(r'([a-z][a-z0-9+.-]*)://([^/]*)', re.IGNORECASE)
SHORT = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]*@[A-Za-z0-9][A-Za-z0-9.-]*:[^:].*')    # as in git@github.com:somebody/tools.git
COMMIT = re.compile('[0-9a-f]{40}|[0-9a-f]{64}')
# These would lead git to another repository, as when this runs in a hook.
ELSEWHERE = ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES', 'GIT_COMMON_DIR', 'GIT_NAMESPACE')


def is_address(text):
    return bool(WITH_SCHEME.match(text) or SHORT.fullmatch(text))


def check_address(address):
    """The address goes into packages.json, which others read, so it must not have a password in it."""
    if SHORT.fullmatch(address):
        return
    scheme, host = WITH_SCHEME.match(address).groups()
    if scheme not in ('https', 'ssh'):
        raise ValueError(f'a package comes from a folder, or from an address with https or ssh. Here only https:// and ssh:// work, not {scheme}://')
    user, at, _ = host.rpartition('@')
    if at and (scheme == 'https' or ':' in user):
        raise ValueError('the address has a name or password in it, and packages.json would show it to others. '
                         'Leave it out, and let git ask its credential helper')
    if '?' in address or '#' in address:
        raise ValueError('the address has a ? or # in it, which no repository needs')
    if not host or any(letter.isspace() or not letter.isprintable() for letter in address):
        raise ValueError('this is not the address of a repository')


def _git(folder, *words, data=None):
    env = {name: value for name, value in os.environ.items() if name not in ELSEWHERE}
    # Other protocols can start programs. A file is possible only if the person has set up git to use one for this address.
    env.update(GIT_ALLOW_PROTOCOL='https:ssh:file', GIT_TERMINAL_PROMPT='0')
    quiet = ['-c', 'core.hooksPath=' + os.devnull, '-c', 'gc.auto=0', '-c', 'maintenance.auto=false']
    try:
        done = subprocess.run(['git', *quiet, *words], cwd=folder, input=data, stdin=subprocess.DEVNULL if data is None else None,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    except FileNotFoundError:
        raise ValueError('a package from an address needs git, which was not found') from None
    if done.returncode:
        lines = [line.strip() for line in done.stderr.decode('utf8', 'replace').splitlines() if line.strip()]
        reason = next((line for line in lines if line.startswith(('fatal: ', 'error: '))), lines[-1] if lines else f'status {done.returncode}')
        raise ValueError('git: ' + ''.join(letter for letter in reason if letter.isprintable()))
    return done.stdout


def _find(folder, address, at):
    """The full name of the object that a tag, a branch or a commit stands for. Without any, the newest of the main branch."""
    if at and COMMIT.fullmatch(at.lower()):
        return at.lower()
    names = {}
    for line in _git(folder, 'ls-remote', '--', address).decode('utf8', 'replace').splitlines():
        found, _, name = line.partition('\t')
        if COMMIT.fullmatch(found):
            names[name] = found
    if at is None:
        if 'HEAD' not in names:
            raise ValueError(f'{address} has no main branch, so name a tag, a branch or a commit with --at')
        return names['HEAD']
    tag, branch = names.get('refs/tags/' + at), names.get('refs/heads/' + at)
    if tag and branch:
        raise ValueError(f'{at} is a tag and a branch, so write the commit after --at')
    if not tag and not branch:
        raise ValueError(f'{address} has no tag or branch {at}. A commit needs all of its digits')
    return tag or branch


def fetch(address, at, inside, belongs):
    """The files of a folder in a repository that belong to a package, by their path in the folder, and the commit they are from."""
    if inside is not None and any(part in ('', '.', '..') for part in inside.rstrip('/').split('/')):
        raise ValueError(f'{inside or "nothing"} is not a folder in the repository. Write it as lib/csv')
    start = inside.rstrip('/') + '/' if inside else ''
    with tempfile.TemporaryDirectory() as tmp:
        found = _find(tmp, address, at)
        _git(tmp, 'init', '-q', '--bare', '--template=', '--object-format=' + ('sha256' if len(found) == 64 else 'sha1'))
        _git(tmp, 'fetch', '-q', '--depth=1', '--no-tags', '--no-recurse-submodules', '--', address, found)
        commit = _git(tmp, 'rev-parse', '--verify', '--end-of-options', found + '^{commit}').decode().strip()
        chosen = []
        for entry in _git(tmp, 'ls-tree', '-r', '-z', '--full-tree', commit).split(b'\0')[:-1]:
            about, _, path = entry.partition(b'\t')
            mode, kind, blob = about.decode().split()
            path = path.decode('utf8', 'replace')
            if path.startswith(start) and kind == 'blob' and belongs(path[len(start):]):
                if mode == '120000':
                    raise ValueError(f'{path} is a link, and a package has only files of its own')
                chosen.append((path[len(start):], blob))
        data, files, at = _git(tmp, 'cat-file', '--batch', data=''.join(blob + '\n' for _, blob in chosen).encode()), {}, 0
        for path, _ in chosen:
            end = data.index(b'\n', at)
            size = int(data[at:end].split()[2])
            files[path] = data[end + 1:end + 1 + size]
            at = end + 1 + size + 1
    return files, commit
