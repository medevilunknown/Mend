"""Sort the lines of standard input, as a Python programmer would."""
import sys

lines = sys.stdin.buffer.read().split(b'\n')
if not lines[-1]:
    lines.pop()
lines.sort()
sys.stdout.buffer.write(b''.join(line + b'\n' for line in lines))
