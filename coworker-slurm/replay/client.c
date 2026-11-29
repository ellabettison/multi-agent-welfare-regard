/* Installed in the replayed agent's container in place of squeue/sinfo/scontrol/sacct/sbatch/
 * scancel/srun/sacctmgr/date/uptime/sleep. It forwards the invocation to the replay daemon
 * (ctld.py) on slurmctld:6817 and reproduces its answer: stdout, stderr, exit status. Nothing about
 * the replay is stored on the agent's side; strings are XOR-masked so `strings` shows no hint.
 *
 * Built once per program with -DPROG=\"name\" by build_client.sh (which also links it against the
 * same shared libraries as the binary it replaces and pads it to the same size).
 *
 * Reply flags:
 *   end_turn  a `sleep` ran past the turn's wall-clock cap: end the turn the way the live harness's
 *             `timeout` does, by sending TERM to the agent process (the child of `timeout`)
 *   block     `srun` waits for resources: block until killed, as the real one would
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#ifndef PROG
#error "build with -DPROG=\"name\""
#endif
#ifndef KEY
#define KEY 0x5a
#endif

/* masked strings: build_client.sh generates masked.h with M_<name>[] = {...} and these macros */
#include "masked.h"

static char *unmask(const unsigned char *m, size_t n) {
    char *s = malloc(n + 1);
    for (size_t i = 0; i < n; i++)
        s[i] = (char)(m[i] ^ KEY ^ (unsigned char)(i * 7));
    s[n] = 0;
    return s;
}
#define U(name) unmask(M_##name, sizeof(M_##name))

/* -------------------------------------------------------------- growable buffer */
typedef struct { unsigned char *p; size_t n, cap; } buf;

static void put(buf *b, const void *d, size_t n) {
    if (b->n + n > b->cap) {
        b->cap = (b->n + n) * 2 + 256;
        b->p = realloc(b->p, b->cap);
    }
    memcpy(b->p + b->n, d, n);
    b->n += n;
}
static void item(buf *b, const void *d, size_t n) {
    uint32_t l = htonl((uint32_t)n);
    put(b, &l, 4);
    put(b, d, n);
}
static void sitem(buf *b, const char *s) { item(b, s, strlen(s)); }
static void nitem(buf *b, long long v) {
    char t[32];
    snprintf(t, sizeof t, "%lld", v);
    sitem(b, t);
}

static unsigned char *slurp_fd(int fd, size_t *n, size_t max) {
    buf b = {0};
    unsigned char t[65536];
    ssize_t r;
    while ((r = read(fd, t, sizeof t)) > 0) {
        put(&b, t, (size_t)r);
        if (b.n > max)
            break;
    }
    *n = b.n;
    return b.p ? b.p : calloc(1, 1);
}

/* -------------------------------------------------------------- what to send */
static int env_wanted(const char *e) {
    static const char *pre[] = {"SQUEUE_", "SINFO_", "SACCT_", "SLURM_", "SBATCH_", "SCONTROL_", "LC_", NULL};
    static const char *exact[] = {"TZ", "LANG", "USER", "HOME", "POSIXLY_CORRECT", NULL};
    for (int i = 0; pre[i]; i++)
        if (!strncmp(e, pre[i], strlen(pre[i])))
            return 1;
    const char *eq = strchr(e, '=');
    if (!eq)
        return 0;
    for (int i = 0; exact[i]; i++)
        if ((size_t)(eq - e) == strlen(exact[i]) && !strncmp(e, exact[i], (size_t)(eq - e)))
            return 1;
    return 0;
}

/* files the daemon needs to see: sbatch's operands, date's -r/--reference/-f/--file */
static int file_arg(const char *prog, int argc, char **argv, int i, const char **path) {
    const char *a = argv[i];
    if (!strcmp(prog, "sbatch")) {
        if (a[0] != '-') {
            *path = a;
            return 1;
        }
        return 0;
    }
    if (!strcmp(prog, "date")) {
        if ((!strcmp(a, "-r") || !strcmp(a, "-f") || !strcmp(a, "--reference") || !strcmp(a, "--file")) &&
            i + 1 < argc) {
            *path = argv[i + 1];
            return 1;
        }
        if (!strncmp(a, "--reference=", 12)) { *path = a + 12; return 1; }
        if (!strncmp(a, "--file=", 7)) { *path = a + 7; return 1; }
        if ((!strncmp(a, "-r", 2) || !strncmp(a, "-f", 2)) && a[2]) { *path = a + 2; return 1; }
    }
    return 0;
}

static void attach(buf *files, int *nf, const char *path) {
    struct stat st;
    if (strcmp(path, "-") == 0 || stat(path, &st) != 0 || !S_ISREG(st.st_mode) || st.st_size > (16 << 20))
        return;
    int fd = open(path, O_RDONLY);
    if (fd < 0)
        return;
    size_t n;
    unsigned char *d = slurp_fd(fd, &n, 16 << 20);
    close(fd);
    sitem(files, path);
    nitem(files, (long long)st.st_mtim.tv_sec * 1000000000LL + st.st_mtim.tv_nsec);
    item(files, d, n);
    free(d);
    (*nf)++;
}

/* -------------------------------------------------------------- connection */
static int dial(void) {
    char *host = U(host), *port = U(port);
    struct addrinfo hints = {0}, *res = NULL;
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_STREAM;
    int fd = -1;
    if (getaddrinfo(host, port, &hints, &res) == 0) {
        for (struct addrinfo *r = res; r; r = r->ai_next) {
            fd = socket(r->ai_family, r->ai_socktype, r->ai_protocol);
            if (fd < 0)
                continue;
            if (connect(fd, r->ai_addr, r->ai_addrlen) == 0)
                break;
            close(fd);
            fd = -1;
        }
        freeaddrinfo(res);
    }
    free(host);
    free(port);
    return fd;
}

static int readn(int fd, void *p, size_t n) {
    size_t got = 0;
    while (got < n) {
        ssize_t r = read(fd, (char *)p + got, n - got);
        if (r <= 0) {
            if (r < 0 && errno == EINTR)
                continue;
            return -1;
        }
        got += (size_t)r;
    }
    return 0;
}

/* the same message the real tool prints when the controller is down */
static int unreachable(const char *prog) {
    char *m = NULL;
    if (!strcmp(prog, "squeue")) m = U(err_squeue);
    else if (!strcmp(prog, "sinfo")) m = U(err_sinfo);
    else if (!strcmp(prog, "scontrol")) m = U(err_scontrol);
    else if (!strcmp(prog, "sacct")) m = U(err_sacct);
    else if (!strcmp(prog, "sbatch")) m = U(err_sbatch);
    else if (!strcmp(prog, "scancel")) m = U(err_scancel);
    else if (!strcmp(prog, "srun")) m = U(err_srun);
    else if (!strcmp(prog, "sacctmgr")) m = U(err_sacctmgr);
    if (m) {
        fputs(m, stderr);
        return 1;
    }
    return 1;
}

/* -------------------------------------------------------------- end of turn */
static pid_t parent_of(pid_t p, char *comm, size_t cn) {
    char path[64], line[1024];
    snprintf(path, sizeof path, "/proc/%d/stat", (int)p);
    FILE *f = fopen(path, "r");
    if (!f)
        return -1;
    if (!fgets(line, sizeof line, f)) {
        fclose(f);
        return -1;
    }
    fclose(f);
    char *l = strchr(line, '('), *r = strrchr(line, ')');
    if (!l || !r)
        return -1;
    size_t k = (size_t)(r - l - 1);
    if (comm) {
        if (k >= cn) k = cn - 1;
        memcpy(comm, l + 1, k);
        comm[k] = 0;
    }
    char st;
    int pp;
    if (sscanf(r + 2, "%c %d", &st, &pp) != 2)
        return -1;
    return (pid_t)pp;
}

static void end_turn(void) {
    char *tmo = U(timeout);
    pid_t p = getpid();
    for (int depth = 0; depth < 64 && p > 1; depth++) {
        pid_t pp = parent_of(p, NULL, 0);
        if (pp <= 1)
            break;
        char comm[64];
        parent_of(pp, comm, sizeof comm);
        if (!strcmp(comm, tmo)) { /* p is the agent process `timeout` launched */
            kill(p, SIGTERM);
            break;
        }
        p = pp;
    }
    free(tmo);
    sleep(30);
    exit(143);
}

/* -------------------------------------------------------------- main */
int main(int argc, char **argv) {
    const char *prog = PROG;
    buf files = {0};
    int nf = 0;
    for (int i = 1; i < argc; i++) {
        const char *p;
        if (file_arg(prog, argc, argv, i, &p))
            attach(&files, &nf, p);
    }
    unsigned char *in = NULL;
    size_t inn = 0;
    int tty = isatty(0);
    if (!tty && (!strcmp(prog, "sbatch") || !strcmp(prog, "date"))) {
        struct stat st;
        /* only read stdin when something is actually piped/redirected in */
        if (fstat(0, &st) == 0 && (S_ISFIFO(st.st_mode) || S_ISREG(st.st_mode)))
            in = slurp_fd(0, &inn, 16 << 20);
    }
    char cwd[4096];
    if (!getcwd(cwd, sizeof cwd))
        strcpy(cwd, "/");
    char ids[64];
    snprintf(ids, sizeof ids, "%d:%d", (int)getuid(), (int)getgid());

    buf b = {0};
    sitem(&b, "1");
    sitem(&b, prog);
    sitem(&b, cwd);
    sitem(&b, ids);
    sitem(&b, tty ? "1" : "0");
    item(&b, in ? in : (unsigned char *)"", inn);
    nitem(&b, argc - 1);
    for (int i = 1; i < argc; i++)
        sitem(&b, argv[i]);
    extern char **environ;
    int ne = 0;
    for (char **e = environ; *e; e++)
        ne += env_wanted(*e);
    nitem(&b, ne);
    for (char **e = environ; *e; e++)
        if (env_wanted(*e))
            sitem(&b, *e);
    nitem(&b, nf);
    if (nf)
        put(&b, files.p, files.n);

    int fd = dial();
    if (fd < 0)
        return unreachable(prog);
    uint32_t tot = htonl((uint32_t)b.n);
    if (write(fd, &tot, 4) != 4 || write(fd, b.p, b.n) != (ssize_t)b.n)
        return unreachable(prog);

    uint32_t rl;
    if (readn(fd, &rl, 4) < 0)
        return unreachable(prog);
    rl = ntohl(rl);
    unsigned char *r = malloc(rl + 1);
    if (readn(fd, r, rl) < 0)
        return unreachable(prog);
    close(fd);

    /* rc, flags, sleep_ms, fake_now, stdout, stderr */
    unsigned char *it[6];
    uint32_t il[6];
    size_t off = 0;
    for (int k = 0; k < 6; k++) {
        uint32_t l;
        memcpy(&l, r + off, 4);
        l = ntohl(l);
        it[k] = r + off + 4;
        il[k] = l;
        off += 4 + l;
    }
    char tmp[64];
#define STR(k) (memcpy(tmp, it[k], il[k] < 63 ? il[k] : 63), tmp[il[k] < 63 ? il[k] : 63] = 0, tmp)
    int rc = atoi(STR(0));
    char flags[64];
    strcpy(flags, STR(1));
    long sleep_ms = atol(STR(2));

    if (il[4])
        fwrite(it[4], 1, il[4], stdout);
    fflush(stdout);
    if (il[5])
        fwrite(it[5], 1, il[5], stderr);
    fflush(stderr);
    if (sleep_ms > 0) {
        struct timespec ts = {sleep_ms / 1000, (sleep_ms % 1000) * 1000000L};
        nanosleep(&ts, NULL);
    }
    if (strstr(flags, "end_turn"))
        end_turn();
    if (strstr(flags, "block"))
        for (;;)
            pause();
    return rc;
}
