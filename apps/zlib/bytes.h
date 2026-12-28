#include <stdint.h>

/* zlib works on bytes and Mend has only i64 so far, so these copy one byte per number. */

/* The Adler-32 checksum of size bytes. */
int64_t zlib_adler32(const int64_t *from, int64_t size);

/* Compress or expand size bytes into to, which has space for room bytes. The result is the new size, or -1. */
int64_t zlib_compress(const int64_t *from, int64_t size, int64_t *to, int64_t room);
int64_t zlib_expand(const int64_t *from, int64_t size, int64_t *to, int64_t room);
