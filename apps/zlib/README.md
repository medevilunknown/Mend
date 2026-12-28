# A round trip through zlib

[`roundtrip.mend`](roundtrip.mend) compresses 4,000 bytes with [zlib](https://zlib.net), expands them again and checks that nothing changed. The checksum is written in Mend and compared with the one from zlib.

```sh
python3 compiler/anvil.py run apps/zlib/roundtrip.mend --with apps/zlib/bytes.c --lib z --test-claims
```

It prints `4000` and then `true` three times: the compressed data is smaller, the data came back the same, and both checksums agree. Run it from the main folder of the repository. zlib comes with the developer tools on macOS. On Debian or Ubuntu, install `zlib1g-dev`.

Mend has no byte type yet, so [`bytes.c`](bytes.c) copies between numbers and bytes. A library that takes 64-bit numbers does not need such a file.
