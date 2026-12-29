"""Check, export and extend a registry of experiments.

    python3 experiments/registry.py check
    python3 experiments/registry.py export --format csv > experiments.csv
    python3 experiments/registry.py template > new.json
    python3 experiments/registry.py import new.json

--file PATH works on another registry, for example one that is not published.
A record is never replaced by an import. null means that something is not known.
"""
import argparse
import csv
import datetime
import json
import sys
from pathlib import Path

SCHEMA = 'mend-experiments/0'
STATUSES = ('proposed', 'running', 'completed', 'failed', 'rejected', 'inconclusive', 'reproduced', 'superseded')
# Where the numbers in a record come from.
VERIFICATION = ('not run', 'reported', 'measured', 'measured and checked')
FIELDS = {
    'id': str, 'title': str, 'date': str, 'contributors': list, 'hypothesis': str, 'motivation': str, 'prior_work': list,
    'implementation': str, 'repository': str, 'commit': str, 'hardware': str, 'dependencies': list, 'inputs': list,
    'reproduce': list, 'expected': str, 'actual': str, 'raw_data': list, 'correctness_checks': list, 'failed_cases': list,
    'limitations': list, 'conclusion': str, 'follow_up': list, 'status': str, 'verification': str, 'privacy': str, 'related': list}
REQUIRED = ('id', 'title', 'date', 'contributors', 'status', 'verification', 'privacy', 'limitations')


def problems(data, root):
    """Everything that is wrong with a registry. The files it names are looked up from root."""
    if data.get('schema') != SCHEMA:
        return [f'the schema is not {SCHEMA}']
    found, ids = [], [r.get('id') for r in data['experiments']]
    for record in data['experiments']:
        name = record.get('id')

        def wrong(message):
            found.append(f'{name}: {message}')

        if ids.count(name) > 1:
            wrong('the ID is used twice')
        if set(record) != set(FIELDS):
            wrong(f'missing or unknown fields: {", ".join(sorted(set(record) ^ set(FIELDS)))}')
            continue
        for field, kind in FIELDS.items():
            value = record[field]
            if value is None and field not in REQUIRED:
                continue
            if not isinstance(value, kind) or not value and field in REQUIRED or kind is list and not all(isinstance(x, str) for x in value):
                wrong(f'{field} is empty or not a {"list of texts" if kind is list else "text"}')
        try:
            datetime.date.fromisoformat(record['date'])
        except (TypeError, ValueError):
            wrong('the date is not like 2026-12-30')
        for field, allowed in ('status', STATUSES), ('verification', VERIFICATION), ('privacy', ('public', 'private')):
            if record[field] not in allowed:
                wrong(f'{field} is not one of: {", ".join(allowed)}')
        if record['privacy'] == 'private' and data['privacy'] == 'public':
            wrong('a private record is in a public registry')
        measured = str(record['verification']).startswith('measured')
        if measured and not (record['raw_data'] and record['reproduce'] and record['commit']):
            wrong('something measured needs raw data, a commit and commands to reproduce it')
        if record['verification'] == 'reported' and record['raw_data']:
            wrong('a result that was only reported has no raw data')
        wrong_files = [path for path in record['raw_data'] or [] if not (root / path).is_file()]
        if wrong_files:
            wrong(f'no such file: {", ".join(wrong_files)}')
        for other in record['related'] or []:
            if other not in ids:
                wrong(f'related to {other}, which is not here')
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--file', type=Path, default=Path(__file__).resolve().parent / 'registry.json')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('check')
    commands.add_parser('template')
    commands.add_parser('export').add_argument('--format', choices=('json', 'csv'), default='json')
    commands.add_parser('import').add_argument('new', type=Path)
    args = parser.parse_args()

    if args.command == 'template':
        empty = {field: [] if kind is list else None for field, kind in FIELDS.items()}
        print(json.dumps({'schema': SCHEMA, 'privacy': 'public', 'experiments': [empty]}, indent=1))
        return
    data = json.loads(args.file.read_text(encoding='utf8'))
    # The files of a registry are named from the folder above it.
    root = args.file.resolve().parent.parent
    if args.command == 'import':
        new = json.loads(args.new.read_text(encoding='utf8'))
        if new.get('schema') != SCHEMA:
            sys.exit(f'{args.new}: the schema is not {SCHEMA}')
        data['experiments'] += new['experiments']
    found = problems(data, root)
    if found:
        sys.exit('\n'.join(found))
    if args.command == 'import':
        args.file.write_text(json.dumps(data, indent=1, ensure_ascii=False) + '\n', encoding='utf8')
    if args.command == 'export' and args.format == 'json':
        print(json.dumps(data, indent=1, ensure_ascii=False))
    elif args.command == 'export':
        table = csv.writer(sys.stdout)
        table.writerow(FIELDS)
        for record in data['experiments']:
            table.writerow('; '.join(value) if isinstance(value, list) else value for value in (record[field] for field in FIELDS))
    else:
        print(f'{len(data["experiments"])} records')


if __name__ == '__main__':
    main()
