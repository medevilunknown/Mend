import sys

lines = words = size = 0
in_word = False
while block := sys.stdin.buffer.read(65536):
    lines += block.count(b'\n')
    words += len(block.split())
    if in_word and not block[:1].isspace():
        words -= 1
    in_word = not block[-1:].isspace()
    size += len(block)
print(lines, words, size, sep='\n')
