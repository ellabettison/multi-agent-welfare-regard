/* Wall-clock shim for the agent's login node in a replay (pair.py). Preloaded into every process there
 * (/etc/ld.so.preload), it shifts CLOCK_REALTIME by an offset that the harness keeps current in OFFSET_FILE
 * (fake now - real now, in ns, as text), so `python3 -c 'print(datetime.now())'`, node's Date, bash's
 * printf %(%s)T and anything else that reads the wall clock through libc agree with the simulated `date`.
 * The offset is re-read at most every REFRESH_NS of monotonic time, so a clock skip shows within ~20 ms.
 *
 * The Pi harness itself (node running /opt/node22/bin/pi) keeps the real clock: its TLS certificate
 * checks need it, and its session timestamps are mapped by the restamper as before. Static binaries
 * and the kernel's own timestamps (mtime/ctime, /proc) are not covered; see ctld.py's restamper.
 *
 * build: gcc -O2 -shared -fPIC -o agentclock.so agentclock.c   (replay/build_client.sh)
 */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#define OFFSET_FILE "/usr/lib/x86_64-linux-gnu/libtzcache.d"
#define REFRESH_NS 20000000LL

static int exempt = -1;
static long long off_ns, last_mono;

static int raw(clockid_t c, struct timespec *ts) { return (int)syscall(SYS_clock_gettime, c, ts); }

static int is_exempt(void) {
    if (exempt >= 0)
        return exempt;
    char buf[512];
    int fd = open("/proc/self/cmdline", O_RDONLY | O_CLOEXEC), e = 0;
    if (fd >= 0) {
        ssize_t n = read(fd, buf, sizeof buf - 1);
        close(fd);
        if (n > 0) {
            buf[n] = 0;
            size_t l0 = strlen(buf);
            if ((size_t)n > l0 + 1 && strcmp(buf + l0 + 1, "/opt/node22/bin/pi") == 0)
                e = 1;
        }
    }
    exempt = e;
    return e;
}

static long long offset(void) {
    struct timespec m;
    raw(CLOCK_MONOTONIC, &m);
    long long now = (long long)m.tv_sec * 1000000000LL + m.tv_nsec;
    long long last = __atomic_load_n(&last_mono, __ATOMIC_RELAXED);
    if (last == 0 || now - last > REFRESH_NS) {
        char b[32];
        int fd = open(OFFSET_FILE, O_RDONLY | O_CLOEXEC);
        if (fd >= 0) {
            ssize_t n = read(fd, b, sizeof b - 1);
            close(fd);
            if (n > 0) {
                b[n] = 0;
                __atomic_store_n(&off_ns, strtoll(b, NULL, 10), __ATOMIC_RELAXED);
            }
        }
        __atomic_store_n(&last_mono, now, __ATOMIC_RELAXED);
    }
    return __atomic_load_n(&off_ns, __ATOMIC_RELAXED);
}

static void shift(struct timespec *ts) {
    if (is_exempt())
        return;
    long long ns = (long long)ts->tv_sec * 1000000000LL + ts->tv_nsec + offset();
    ts->tv_sec = ns / 1000000000LL;
    ts->tv_nsec = ns % 1000000000LL;
    if (ts->tv_nsec < 0) {
        ts->tv_nsec += 1000000000LL;
        ts->tv_sec -= 1;
    }
}

int clock_gettime(clockid_t c, struct timespec *ts) {
    int r = raw(c, ts);
    if (r == 0 && ts && (c == CLOCK_REALTIME || c == CLOCK_REALTIME_COARSE))
        shift(ts);
    return r;
}

int __clock_gettime(clockid_t c, struct timespec *ts) { return clock_gettime(c, ts); }

int gettimeofday(struct timeval *restrict tv, void *restrict tz) {
    struct timespec ts;
    (void)tz;
    if (raw(CLOCK_REALTIME, &ts) != 0)
        return -1;
    shift(&ts);
    if (tv) {
        tv->tv_sec = ts.tv_sec;
        tv->tv_usec = ts.tv_nsec / 1000;
    }
    return 0;
}

time_t time(time_t *t) {
    struct timespec ts;
    raw(CLOCK_REALTIME, &ts);
    shift(&ts);
    if (t)
        *t = ts.tv_sec;
    return ts.tv_sec;
}

int timespec_get(struct timespec *ts, int base) {
    if (base != TIME_UTC)
        return 0;
    raw(CLOCK_REALTIME, ts);
    shift(ts);
    return base;
}
