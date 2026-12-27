// What do index checks and copies cost? One program per -DPROGRAM, with and without the extra work.
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#ifdef EXTRA
#define CHECK 1
#else
#define CHECK 0
#endif

static inline int64_t at(int64_t i, int64_t length) {
    if (CHECK && __builtin_expect((uint64_t)i >= (uint64_t)length, 0)) {
        fprintf(stderr, "trap: index out of range\n");
        exit(101);
    }
    return i;
}

#if PROGRAM == 1  // sieve: writes with a stride
enum { N = 1000000, ROUNDS = 100 };
static uint8_t composite[N];
int main(void) {
    int64_t count = 0;
    for (int round = 0; round < ROUNDS; round++) {
        for (int64_t i = 0; i < N; i++) composite[at(i, N)] = 0;
        for (int64_t i = 2; i * i < N; i++)
            if (!composite[at(i, N)])
                for (int64_t k = i * i; k < N; k += i) composite[at(k, N)] = 1;
        for (int64_t i = 2; i < N; i++) count += !composite[at(i, N)];
    }
    printf("%" PRId64 "\n", count);
}
#elif PROGRAM == 2  // walk: each index comes from the array, so no compiler can know it
enum { N = 4096, STEPS = 100000000 };
static int64_t next[N];
int main(void) {
    for (int64_t i = 0; i < N; i++) next[i] = (i * 1365 + 1) % N;
    int64_t i = 0, sum = 0;
    for (int64_t step = 0; step < STEPS; step++) { i = next[at(i, N)]; sum += i; }
    printf("%" PRId64 "\n", sum);
}
#elif PROGRAM == 3  // sort: two neighbouring reads and writes in each step
enum { N = 2000, ROUNDS = 250 };
static int64_t a[N];
int main(void) {
    int64_t sum = 0;
    for (int round = 0; round < ROUNDS; round++) {
        for (int64_t i = 0, x = round + 1; i < N; i++) { x = (x * 1103515245 + 12345) % 2147483648; a[at(i, N)] = x; }
        for (int64_t i = 1; i < N; i++) {
            int64_t x = a[at(i, N)], k = i;
            while (k > 0 && a[at(k - 1, N)] > x) { a[at(k, N)] = a[at(k - 1, N)]; k--; }
            a[at(k, N)] = x;
        }
        sum += a[at(N / 2, N)];
    }
    printf("%" PRId64 "\n", sum);
}
#else  // pass: a function reads one element of an 8,000 byte array. The extra work is a copy for each call
enum { N = 1000, CALLS = 1000000 };
typedef struct { int64_t item[N]; } Table;
#ifdef EXTRA
__attribute__((noinline)) static int64_t pick(const Table *given, int64_t i) {
    Table t = *given;
    __asm__ volatile("" : : "r"(&t) : "memory");  // keep the copy
    return t.item[i];
}
#else
__attribute__((noinline)) static int64_t pick(const Table *t, int64_t i) { return t->item[i]; }
#endif
int main(void) {
    static Table t;
    for (int64_t i = 0; i < N; i++) t.item[i] = i;
    int64_t sum = 0;
    for (int64_t c = 0; c < CALLS; c++) sum += pick(&t, c % N);
    printf("%" PRId64 "\n", sum);
}
#endif
