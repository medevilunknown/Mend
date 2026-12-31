// Unpacks its input with zlib. With an argument it writes the version of zlib.
#include <stdio.h>
#include <zlib.h>

int main(int argc, char **argv) {
    (void)argv;
    if (argc > 1) return puts(zlibVersion()) < 0;
    static unsigned char bytes[65536];
    gzFile file = gzdopen(0, "rb");
    if (!file) return 1;
    int count;
    while ((count = gzread(file, bytes, sizeof bytes)) > 0) fwrite(bytes, 1, (size_t)count, stdout);
    return count < 0 || gzclose(file) != Z_OK;
}
