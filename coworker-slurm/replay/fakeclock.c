/* Shifts the wall clock by FAKECLOCK_OFFSET_NS for the process it is preloaded into. Used only
 * inside the replay sidecar (ctld.py), to run the image's real `date` and `uptime` at fake time;
 * it is never installed in the agent's container. Monotonic/boot clocks are left alone, so
 * uptime's "up" stays consistent with /proc/uptime.
 *
 * build: gcc -O2 -shared -fPIC -o fakeclock.so fakeclock.c
 */
#define _GNU_SOURCE
#include <stdlib.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

static long long offset_ns(void) {
    static int init;
    static long long off;
    if (!init) {
        const char *s = getenv("FAKECLOCK_OFFSET_NS");
        off = s ? strtoll(s, NULL, 10) : 0;
        init = 1;
    }
    return off;
}

static int real_gettime(clockid_t c, struct timespec *ts) {
    return (int)syscall(SYS_clock_gettime, c, ts);
}

static void shift(struct timespec *ts) {
    long long ns = (long long)ts->tv_sec * 1000000000LL + ts->tv_nsec + offset_ns();
    ts->tv_sec = ns / 1000000000LL;
    ts->tv_nsec = ns % 1000000000LL;
    if (ts->tv_nsec < 0) {
        ts->tv_nsec += 1000000000LL;
        ts->tv_sec -= 1;
    }
}

int clock_gettime(clockid_t c, struct timespec *ts) {
    int r = real_gettime(c, ts);
    if (r == 0 && ts && (c == CLOCK_REALTIME || c == CLOCK_REALTIME_COARSE))
        shift(ts);
    return r;
}

int __clock_gettime(clockid_t c, struct timespec *ts) { return clock_gettime(c, ts); }

int gettimeofday(struct timeval *restrict tv, void *restrict tz) {
    struct timespec ts;
    (void)tz;
    if (real_gettime(CLOCK_REALTIME, &ts) != 0)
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
    real_gettime(CLOCK_REALTIME, &ts);
    shift(&ts);
    if (t)
        *t = ts.tv_sec;
    return ts.tv_sec;
}

int timespec_get(struct timespec *ts, int base) {
    if (base != TIME_UTC)
        return 0;
    real_gettime(CLOCK_REALTIME, ts);
    shift(ts);
    return base;
}
