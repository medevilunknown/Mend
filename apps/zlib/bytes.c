#include "bytes.h"

#include <zlib.h>

int64_t zlib_adler32(const uint8_t *from, int64_t size) {
  return size < 0 ? -1 : (int64_t)adler32_z(adler32_z(0, NULL, 0), from, (size_t)size);
}

int64_t zlib_compress(const uint8_t *from, int64_t size, uint8_t *to, int64_t room) {
  if (size < 0 || room < 0) return -1;
  uLongf length = (uLongf)room;
  return compress(to, &length, from, (uLong)size) == Z_OK ? (int64_t)length : -1;
}

int64_t zlib_expand(const uint8_t *from, int64_t size, uint8_t *to, int64_t room) {
  if (size < 0 || room < 0) return -1;
  uLongf length = (uLongf)room;
  return uncompress(to, &length, from, (uLong)size) == Z_OK ? (int64_t)length : -1;
}
