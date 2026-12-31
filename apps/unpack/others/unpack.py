"""Unpacks its input with the library of Python, which uses zlib."""
import gzip
import shutil
import sys

with gzip.open(sys.stdin.buffer) as file:
    shutil.copyfileobj(file, sys.stdout.buffer, 65536)
