#include "bytes.h"

#include <stdlib.h>
#include <zlib.h>

/* Copies the numbers into new bytes. NULL when one is not a byte or there is no memory. */
static Bytef *pack(const int64_t *from, int64_t size) {
  Bytef *bytes = size < 0 ? NULL : malloc((size_t)size + 1);
  for (int64_t i = 0; bytes && i < size; i++) {
    if (from[i] < 0 || from[i] > 255) {
      free(bytes);
      return NULL;
    }
    bytes[i] = (Bytef)from[i];
  }
  return bytes;
}

int64_t zlib_adler32(const int64_t *from, int64_t size) {
  Bytef *bytes = pack(from, size);
  if (!bytes) return -1;
  uLong sum = adler32_z(adler32_z(0, NULL, 0), bytes, (size_t)size);
  free(bytes);
  return (int64_t)sum;
}

static int64_t convert(int (*step)(Bytef *, uLongf *, const Bytef *, uLong), const int64_t *from, int64_t size,
                       int64_t *to, int64_t room) {
  Bytef *in = pack(from, size);
  Bytef *out = room < 0 ? NULL : malloc((size_t)room + 1);
  uLongf length = (uLongf)room;
  int64_t result = -1;
  if (in && out && step(out, &length, in, (uLong)size) == Z_OK) {
    for (uLongf i = 0; i < length; i++) to[i] = out[i];
    result = (int64_t)length;
  }
  free(in);
  free(out);
  return result;
}

int64_t zlib_compress(const int64_t *from, int64_t size, int64_t *to, int64_t room) {
  return convert(compress, from, size, to, room);
}

int64_t zlib_expand(const int64_t *from, int64_t size, int64_t *to, int64_t room) {
  return convert(uncompress, from, size, to, room);
}
