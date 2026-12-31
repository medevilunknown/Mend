// The steps of unpack.mend in C, for comparing the time. It reads one gzip file without a name from its input.
// With -DNO_BITS it uses the ways around bit operations that the Mend program needs.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned char in[65536], out[65536];
static size_t count, at, used, written;
static int64_t held, bits, total;
static int ended;

#ifdef NO_BITS
static int64_t power[57];
static unsigned char xors[65536], table[1024], sum[4];
#define LOW(n) (held % power[n])
#define DROP(n) (held /= power[n])
#define PICK(size) (held % (size))
#define SHIFTED(byte) ((byte) * power[bits])
#else
static uint32_t table[256], sum;
#define LOW(n) (held & (((int64_t)1 << (n)) - 1))
#define DROP(n) (held >>= (n))
#define PICK(size) (held & ((size) - 1))
#define SHIFTED(byte) ((int64_t)(byte) << bits)
#endif

static void fail(const char *reason) { fflush(stdout); fprintf(stderr, "unpack: %s\n", reason); exit(1); }

static void prepare(void) {
#ifdef NO_BITS
    power[0] = 1;
    for (int i = 1; i < 57; i++) power[i] = 2 * power[i - 1];
    for (int i = 0; i < 65536; i++) xors[i] = (unsigned char)(i / 256 ^ i % 256);
#endif
    for (uint32_t i = 0; i < 256; i++) {
        uint32_t c = i;
        for (int k = 0; k < 8; k++) c = c & 1 ? c >> 1 ^ 0xEDB88320u : c >> 1;
#ifdef NO_BITS
        for (int k = 0; k < 4; k++) table[4 * i + k] = (unsigned char)(c >> 8 * k);
#else
        table[i] = c;
#endif
    }
}

static void add_to_sum(size_t from, size_t end) {
#ifdef NO_BITS
    int64_t a = sum[0], b = sum[1], c = sum[2], d = sum[3];
    for (size_t i = from; i < end; i++) {
        int64_t entry = 4 * (int64_t)xors[256 * a + out[i]];
        a = xors[256 * b + table[entry]];
        b = xors[256 * c + table[entry + 1]];
        c = xors[256 * d + table[entry + 2]];
        d = table[entry + 3];
    }
    sum[0] = (unsigned char)a; sum[1] = (unsigned char)b; sum[2] = (unsigned char)c; sum[3] = (unsigned char)d;
#else
    uint32_t c = sum;
    for (size_t i = from; i < end; i++) c = table[(c ^ out[i]) & 255] ^ c >> 8;
    sum = c;
#endif
}

static int64_t value(void) {
#ifdef NO_BITS
    return (int64_t)(255 - sum[0]) + 256 * (255 - sum[1]) + 65536 * (255 - sum[2]) + 16777216 * (int64_t)(255 - sum[3]);
#else
    return (int64_t)(sum ^ 0xFFFFFFFFu);
#endif
}

static void fill(void) {
    while (bits < 48 && !ended) {
        if (at == count) {
            count = fread(in, 1, sizeof in, stdin);
            at = 0;
            ended = count == 0;
        } else {
            held += SHIFTED((int64_t)in[at++]);
            bits += 8;
        }
    }
}

static int64_t take(int n) {
    fill();
    if (bits < n) fail("the file ends too early");
    int64_t result = LOW(n);
    DROP(n);
    bits -= n;
    return result;
}

typedef struct { int64_t size, entries[32768]; } Codes;

static int64_t symbol(const Codes *codes) {
    fill();
    int64_t entry = codes->entries[PICK(codes->size)], n = entry % 16;
    if (n == 0 || n > bits) fail("a code that nothing stands for");
    DROP(n);
    bits -= n;
    return entry / 16;
}

static void flush(void) {
    add_to_sum(written, used);
    fwrite(out + written, 1, used - written, stdout);
    written = used;
}

static void put(unsigned char byte) {
    out[used++] = byte;
    total++;
    if (used == sizeof out) { flush(); used = written = 0; }
}

static void make(Codes *codes, const int *lengths, int n, int may_be_single) {
    int longest = 1;
    for (int i = 0; i < n; i++) if (lengths[i] > longest) longest = lengths[i];
    int64_t size = (int64_t)1 << longest, groups = size / 2, done = 0;
    memset(codes->entries, 0, (size_t)size * sizeof *codes->entries);
    codes->size = size;
    for (int length = 1; length <= longest; length++, groups /= 2)
        for (int i = 0; i < n; i++) if (lengths[i] == length) {
            if (done + groups > size) fail("the codes of a block are wrong");
            int64_t step = size / groups, code = done / groups, to = 0;
            for (int64_t bit = step / 2; bit > 0; bit /= 2, code /= 2) to += code % 2 * bit;
            for (; to < size; to += step) codes->entries[to] = 16 * i + length;
            done += groups;
        }
    if (done < size && !(may_be_single && longest == 1)) fail("the codes of a block are wrong");
}

static Codes symbols, distances;

static void read_codes(int kind) {
    int lengths[320] = {0};
    if (kind == 1) {
        for (int i = 0; i < 320; i++) lengths[i] = i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : i < 288 ? 8 : 5;
        make(&symbols, lengths, 288, 0);
        make(&distances, lengths + 288, 32, 0);
        return;
    }
    static const int order[19] = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15};
    int n = (int)take(5) + 257, m = (int)take(5) + 1, k = (int)take(4) + 4, first[19] = {0};
    if (n > 286 || m > 30) fail("the codes of a block are wrong");
    for (int i = 0; i < k; i++) first[order[i]] = (int)take(3);
    make(&symbols, first, 19, 0);
    for (int i = 0; i < n + m;) {
        int next = (int)symbol(&symbols), length = next, times = 1;
        if (next == 16) { if (i == 0) fail("the codes of a block are wrong"); length = lengths[i - 1]; times = 3 + (int)take(2); }
        if (next > 16) length = 0;
        if (next == 17) times = 3 + (int)take(3);
        if (next == 18) times = 11 + (int)take(7);
        if (times > n + m - i) fail("the codes of a block are wrong");
        while (times--) lengths[i++] = length;
    }
    if (lengths[256] == 0) fail("the codes of a block are wrong");
    make(&symbols, lengths, n, 0);
    make(&distances, lengths + n, m, 1);
}

static int64_t plus(int64_t first, int n) { return n == 0 ? first : first + take(n); }

static void packed_block(void) {
    int64_t next;
    while ((next = symbol(&symbols)) != 256) {
        if (next > 285) fail("a code that nothing stands for");
        if (next < 256) { put((unsigned char)next); continue; }
        int code = (int)next - 257;
        int64_t length = code < 8 ? code + 3 : code == 28 ? 258 : plus(((int64_t)(4 + code % 4) << (code / 4 - 1)) + 3, code / 4 - 1);
        code = (int)symbol(&distances);
        if (code > 29) fail("a code that nothing stands for");
        int64_t distance = code < 4 ? code + 1 : plus(((int64_t)(2 + code % 2) << (code / 2 - 1)) + 1, code / 2 - 1);
        if (distance > total) fail("a repeat of bytes before the start");
        size_t from = (used + sizeof out - (size_t)distance) % sizeof out;
        while (length--) {
            put(out[from]);
            if (++from == sizeof out) from = 0;
        }
    }
}

int main(void) {
    prepare();
    if (take(24) != 0x088b1f || take(8) != 0) fail("this is not a gzip file without a name");
    take(48);
#ifdef NO_BITS
    memset(sum, 255, 4);
#else
    sum = 0xFFFFFFFFu;
#endif
    for (int last = 0; !last;) {
        last = (int)take(1);
        int kind = (int)take(2);
        if (kind == 3) fail("a block of an unknown kind");
        if (kind == 0) {
            take((int)(bits % 8));
            int64_t length = take(16);
            if (length + take(16) != 65535) fail("the length of a block is wrong");
            while (length--) put((unsigned char)take(8));
        } else {
            read_codes(kind);
            packed_block();
        }
    }
    flush();
    take((int)(bits % 8));
    if (take(32) != value()) fail("the checksum is wrong");
    if (take(32) != total % 4294967296) fail("the length is wrong");
    return 0;
}
