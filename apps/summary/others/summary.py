"""The same summary with Python's csv module."""
import csv
import io
import math
import re
import sys

NUMBER = re.compile(r'[ \t]*[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][+-]?[0-9]+)?[ \t]*').fullmatch


def text(x):
    shown = repr(x)
    return shown[:-2] if shown.endswith('.0') else shown


class Column:
    def __init__(self, name):
        self.name = name
        self.numbers = self.empty = self.others = 0
        self.total = self.lost = 0.0
        self.smallest, self.largest = math.inf, -math.inf

    def add(self, cell):
        if NUMBER(cell) and math.isfinite(x := float(cell)):
            self.numbers += 1
            if x < self.smallest:
                self.smallest = x
            if x > self.largest:
                self.largest = x
            total = self.total + x
            if abs(self.total) >= abs(x):
                self.lost += (self.total - total) + x
            else:
                self.lost += (x - total) + self.total
            self.total = total
        elif cell.strip(' \t'):
            self.others += 1
        else:
            self.empty += 1

    def row(self):
        found = [self.name, self.numbers, self.empty, self.others]
        if not self.numbers:
            return [*found, '', '', '', '']
        total = self.total + self.lost if math.isfinite(self.total) else self.total
        average = total / self.numbers
        if math.isfinite(total):
            # The total is rounded, so the average can be just outside of the numbers.
            average = min(max(average, self.smallest), self.largest)
        return [*found, *map(text, (total, average, self.smallest, self.largest))]


def main():
    csv.field_size_limit(sys.maxsize)
    source = io.TextIOWrapper(sys.stdin.buffer, encoding='utf-8-sig', errors='surrogateescape', newline='')
    rows = (row for row in csv.reader(source) if row)
    columns = [Column(name) for name in next(rows, [])]
    for row in rows:
        if len(row) > len(columns):
            sys.exit('summary: more cells than the first line has')
        for column, cell in zip(columns, row + [''] * (len(columns) - len(row))):
            column.add(cell)
    out = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='surrogateescape', newline='')
    writer = csv.writer(out, lineterminator='\n')
    writer.writerow(['column', 'numbers', 'empty', 'other', 'sum', 'average', 'smallest', 'largest'])
    writer.writerows(column.row() for column in columns)
    out.flush()


if __name__ == '__main__':
    main()
