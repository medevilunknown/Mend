def sieve(limit):
    composite = [False] * 1000000
    count = 0
    n = 2
    while n < limit:
        if not composite[n]:
            count += 1
            multiple = n * n
            while multiple < limit:
                composite[multiple] = True
                multiple += n
        n += 1
    return count


def main():
    total = 0
    for step in range(30):
        total += sieve(1000000 - step * 1000)
    print(total)


main()
