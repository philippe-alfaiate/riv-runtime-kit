/*
 * rivsign: generate and use signing keys for a custom-key Rive runtime build.
 *
 * Uses libhydrogen (the same fork and commit the Rive runtime links), with the
 * signing context "RiveCode" the runtime verifies against.
 *
 *   rivsign keygen <secret.key> <public.key>   new key pair (hex files)
 *   rivsign sign   <secret.key> <in> <out.sig>  64-byte signature over <in>
 *   rivsign verify <public.key> <in> <in.sig>   exit 0 if valid
 *   rivsign c-array <public.key>                print the key as C bytes
 *
 * MIT License, part of riv-runtime-kit. Not affiliated with or endorsed by Rive.
 */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#include "hydrogen.h"

#define CONTEXT "RiveCode"

static void die(const char *msg) {
    fprintf(stderr, "rivsign: %s\n", msg);
    exit(1);
}

static unsigned char *read_file(const char *path, size_t *len) {
    FILE *f = fopen(path, "rb");
    if (!f) {
        fprintf(stderr, "rivsign: cannot open %s: %s\n", path, strerror(errno));
        exit(1);
    }
    size_t cap = 1 << 16, n = 0;
    unsigned char *buf = malloc(cap);
    size_t r;
    while (buf && (r = fread(buf + n, 1, cap - n, f)) > 0) {
        n += r;
        if (n == cap) buf = realloc(buf, cap *= 2);
    }
    fclose(f);
    if (!buf) die("out of memory");
    *len = n;
    return buf;
}

static void write_hex(const char *path, const unsigned char *b, size_t n, mode_t mode) {
    FILE *f = fopen(path, "wx"); /* never overwrite an existing key */
    if (!f) {
        fprintf(stderr, "rivsign: cannot create %s: %s\n", path, strerror(errno));
        exit(1);
    }
    for (size_t i = 0; i < n; i++) fprintf(f, "%02x", b[i]);
    fputc('\n', f);
    fclose(f);
    chmod(path, mode);
}

static void read_hex(const char *path, unsigned char *out, size_t n) {
    size_t len;
    unsigned char *txt = read_file(path, &len);
    size_t j = 0;
    for (size_t i = 0; i + 1 < len && j < n; i += 2) {
        unsigned int v;
        char pair[3] = {(char)txt[i], (char)txt[i + 1], 0};
        if (sscanf(pair, "%02x", &v) != 1) break;
        out[j++] = (unsigned char)v;
    }
    free(txt);
    if (j != n) {
        fprintf(stderr, "rivsign: %s does not hold a %zu-byte hex key\n", path, n);
        exit(1);
    }
}

int main(int argc, char **argv) {
    if (hydro_init() != 0) die("libhydrogen init failed");
    if (argc == 4 && !strcmp(argv[1], "keygen")) {
        hydro_sign_keypair kp;
        hydro_sign_keygen(&kp);
        write_hex(argv[2], kp.sk, sizeof kp.sk, 0600);
        write_hex(argv[3], kp.pk, sizeof kp.pk, 0644);
        hydro_memzero(&kp, sizeof kp);
        return 0;
    }
    if (argc == 5 && !strcmp(argv[1], "sign")) {
        unsigned char sk[hydro_sign_SECRETKEYBYTES], sig[hydro_sign_BYTES];
        read_hex(argv[2], sk, sizeof sk);
        size_t len;
        unsigned char *msg = read_file(argv[3], &len);
        if (hydro_sign_create(sig, msg, len, CONTEXT, sk) != 0) die("signing failed");
        hydro_memzero(sk, sizeof sk);
        FILE *f = fopen(argv[4], "wb");
        if (!f || fwrite(sig, 1, sizeof sig, f) != sizeof sig) die("cannot write signature");
        fclose(f);
        free(msg);
        return 0;
    }
    if (argc == 5 && !strcmp(argv[1], "verify")) {
        unsigned char pk[hydro_sign_PUBLICKEYBYTES];
        read_hex(argv[2], pk, sizeof pk);
        size_t len, slen;
        unsigned char *msg = read_file(argv[3], &len);
        unsigned char *sig = read_file(argv[4], &slen);
        int ok = slen == hydro_sign_BYTES && hydro_sign_verify(sig, msg, len, CONTEXT, pk) == 0;
        puts(ok ? "valid" : "INVALID");
        return ok ? 0 : 2;
    }
    if (argc == 3 && !strcmp(argv[1], "c-array")) {
        unsigned char pk[hydro_sign_PUBLICKEYBYTES];
        read_hex(argv[2], pk, sizeof pk);
        for (size_t i = 0; i < sizeof pk; i++) printf("%s%u", i ? ", " : "", pk[i]);
        putchar('\n');
        return 0;
    }
    fprintf(stderr,
            "usage:\n"
            "  rivsign keygen  <secret.key> <public.key>\n"
            "  rivsign sign    <secret.key> <in> <out.sig>\n"
            "  rivsign verify  <public.key> <in> <in.sig>\n"
            "  rivsign c-array <public.key>\n");
    return 1;
}
