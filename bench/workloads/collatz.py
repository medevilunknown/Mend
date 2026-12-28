def steps(n):
    count = 0
    while n != 1:
        if n % 2 == 0:
            n = n // 2
        else:
            n = n * 3 + 1
        count += 1
    return count


def main():
    best = 0
    for n in range(1, 1000000):
        found = steps(n)
        if found > best:
            best = found
    print(best)


main()
