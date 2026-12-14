#define _GNU_SOURCE
#include <arpa/inet.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

/* Pin dlsym to GLIBC_2.2.5 so it loads inside older SteamLinuxRuntime containers */
__asm__(".symver dlsym,dlsym@GLIBC_2.2.5");

/* Fixed addresses in the non-PIE 64-bit SuperHexagon binary */
#define ADDR_SUPERHEX_APP 0x7f5808UL
#define OFF_TICKS         0x2894UL /* float: 60 ticks per second */
#define OFF_STAGE         0x5424UL /* int: < 0 when in menu */
#define OFF_STATE         0x5584UL /* int: 0 = alive/playing, != 0 = dead/gameover */

#define DEFAULT_PORT 47291
#define SEND_INTERVAL_NS 50000000L /* 50 ms (~20 Hz) */

static int initialized = 0;

/* Auto-deafen UDP state */
static void (*real_SDL_GL_SwapWindow)(void *window) = NULL;
static int sock_fd = -1;
static struct sockaddr_in dest_addr;
static int64_t last_send_ns = 0;

/* Speedhack state */
static double speed = 1.0;
static char speed_str[32] = "1";
static char cache_dir[512] = "";

static uint32_t (*real_SDL_GetTicks)(void) = NULL;
static uint64_t (*real_SDL_GetTicks64)(void) = NULL;
static uint64_t (*real_SDL_GetPerformanceCounter)(void) = NULL;

static FILE *(*real_fopen)(const char *pathname, const char *mode) = NULL;
static FILE *(*real_fopen64)(const char *pathname, const char *mode) = NULL;
static int (*real_open)(const char *pathname, int flags, ...) = NULL;
static int (*real_open64)(const char *pathname, int flags, ...) = NULL;

static int ticks_init = 0;
static uint32_t base_ticks = 0;
static int ticks64_init = 0;
static uint64_t base_ticks64 = 0;
static int perf_init = 0;
static uint64_t base_perf = 0;

static int parse_port(const char *s) {
    int p = 0;
    for (; *s >= '0' && *s <= '9'; s++) {
        p = p * 10 + (*s - '0');
        if (p >= 65536) return -1;
    }
    return (*s == '\0' && p > 0) ? p : -1;
}

static double parse_positive_double(const char *s) {
    double val = 0.0;
    double frac = 0.1;
    int seen_dot = 0;
    int any_digit = 0;
    while (*s == ' ' || *s == '\t' || *s == '\n' || *s == '\r') s++;
    for (; *s; s++) {
        if (*s >= '0' && *s <= '9') {
            any_digit = 1;
            if (!seen_dot) {
                val = val * 10.0 + (*s - '0');
            } else {
                val += (*s - '0') * frac;
                frac *= 0.1;
            }
        } else if (*s == '.' && !seen_dot) {
            seen_dot = 1;
        } else if (*s == '\n' || *s == '\r' || *s == ' ' || *s == '\t') {
            break;
        } else {
            return -1.0;
        }
    }
    return (any_digit && val > 0.0) ? val : -1.0;
}

static void format_speed_str(double v, char *out, size_t cap) {
    snprintf(out, cap, "%.4f", v);
    size_t len = strlen(out);
    while (len > 0 && out[len - 1] == '0') {
        out[--len] = '\0';
    }
    if (len > 0 && out[len - 1] == '.') {
        out[--len] = '\0';
    }
}

static void init_tools(void) {
    if (initialized) return;
    initialized = 1;

    real_SDL_GL_SwapWindow = (void (*)(void *))dlsym(RTLD_NEXT, "SDL_GL_SwapWindow");
    real_SDL_GetTicks = (uint32_t (*)(void))dlsym(RTLD_NEXT, "SDL_GetTicks");
    real_SDL_GetTicks64 = (uint64_t (*)(void))dlsym(RTLD_NEXT, "SDL_GetTicks64");
    real_SDL_GetPerformanceCounter = (uint64_t (*)(void))dlsym(RTLD_NEXT, "SDL_GetPerformanceCounter");
    real_fopen = (FILE *(*)(const char *, const char *))dlsym(RTLD_NEXT, "fopen");
    real_fopen64 = (FILE *(*)(const char *, const char *))dlsym(RTLD_NEXT, "fopen64");
    real_open = (int (*)(const char *, int, ...))dlsym(RTLD_NEXT, "open");
    real_open64 = (int (*)(const char *, int, ...))dlsym(RTLD_NEXT, "open64");

    /* UDP socket for auto-deafen telemetry */
    int port = DEFAULT_PORT;
    const char *env_port = getenv("SH_DEAFEN_PORT");
    if (env_port && *env_port) {
        int p = parse_port(env_port);
        if (p > 0) port = p;
    }

    sock_fd = socket(AF_INET, SOCK_DGRAM | SOCK_NONBLOCK, 0);
    if (sock_fd >= 0) {
        memset(&dest_addr, 0, sizeof(dest_addr));
        dest_addr.sin_family = AF_INET;
        dest_addr.sin_port = htons((uint16_t)port);
        dest_addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    }

    /* Speedhack config: env SH_SPEED overrides ~/.config/superhexagon-tools/speed.txt */
    const char *env_speed = getenv("SH_SPEED");
    if (env_speed && *env_speed) {
        double v = parse_positive_double(env_speed);
        if (v > 0.0) speed = v;
    } else if (real_fopen) {
        const char *xdg_cfg = getenv("XDG_CONFIG_HOME");
        const char *home = getenv("HOME");
        char cfg_path[512] = "";
        if (xdg_cfg && *xdg_cfg) {
            snprintf(cfg_path, sizeof(cfg_path), "%s/superhexagon-tools/speed.txt", xdg_cfg);
        } else if (home && *home) {
            snprintf(cfg_path, sizeof(cfg_path), "%s/.config/superhexagon-tools/speed.txt", home);
        }
        if (cfg_path[0]) {
            FILE *f = real_fopen(cfg_path, "r");
            if (f) {
                char line[64];
                if (fgets(line, sizeof(line), f)) {
                    double v = parse_positive_double(line);
                    if (v > 0.0) speed = v;
                }
                fclose(f);
            }
        }
    }

    format_speed_str(speed, speed_str, sizeof(speed_str));

    const char *xdg_cache = getenv("XDG_CACHE_HOME");
    const char *home = getenv("HOME");
    if (xdg_cache && *xdg_cache) {
        snprintf(cache_dir, sizeof(cache_dir), "%s/superhexagon-tools/%s", xdg_cache, speed_str);
    } else if (home && *home) {
        snprintf(cache_dir, sizeof(cache_dir), "%s/.cache/superhexagon-tools/%s", home, speed_str);
    }
}

static const char *maybe_redirect_music(const char *pathname, char *buf, size_t cap) {
    init_tools();
    if (!pathname || !cache_dir[0] || speed == 1.0) return pathname;

    /* The game opens "music/musicN.dat" (relative to its data dir). Only redirect when the
       parent directory is exactly "music" and the name is music<1-2 digits>.dat. */
    const char *base = strrchr(pathname, '/');
    if (!base || base == pathname) return pathname;
    base++;

    if (strncmp(base, "music", 5) != 0) return pathname;
    const char *p = base + 5;
    int digits = 0;
    while (*p >= '0' && *p <= '9' && digits < 3) { p++; digits++; }
    if (digits < 1 || digits > 2 || strcmp(p, ".dat") != 0) return pathname;

    /* Parent component: the text between the previous '/' (or start) and base - 1 */
    const char *dir_end = base - 1;
    const char *dir_start = dir_end;
    while (dir_start > pathname && dir_start[-1] != '/') dir_start--;
    if ((size_t)(dir_end - dir_start) != 5 || strncmp(dir_start, "music", 5) != 0) return pathname;

    snprintf(buf, cap, "%s/%s", cache_dir, base);
    if (access(buf, R_OK) == 0) {
        return buf;
    }
    return pathname;
}

void SDL_GL_SwapWindow(void *window) {
    init_tools();

    if (sock_fd >= 0) {
        struct timespec ts;
        clock_gettime(CLOCK_MONOTONIC, &ts);
        int64_t now_ns = (int64_t)ts.tv_sec * 1000000000LL + ts.tv_nsec;

        if (now_ns - last_send_ns >= SEND_INTERVAL_NS) {
            last_send_ns = now_ns;
            uintptr_t app = *(volatile uintptr_t *)ADDR_SUPERHEX_APP;
            if (app > 0x10000) {
                float ticks = *(volatile float *)(app + OFF_TICKS);
                int stage = *(volatile int *)(app + OFF_STAGE);
                int state = *(volatile int *)(app + OFF_STATE);
                float secs = ticks / 60.0f;

                char buf[64];
                int len = snprintf(buf, sizeof(buf), "S %d %d %.3f\n", stage, state, secs);
                if (len > 0) {
                    sendto(sock_fd, buf, (size_t)len, MSG_DONTWAIT,
                           (struct sockaddr *)&dest_addr, sizeof(dest_addr));
                }
            }
        }
    }

    if (real_SDL_GL_SwapWindow) {
        real_SDL_GL_SwapWindow(window);
    }
}

uint32_t SDL_GetTicks(void) {
    init_tools();
    if (!real_SDL_GetTicks) return 0;
    uint32_t now = real_SDL_GetTicks();
    if (!ticks_init) {
        ticks_init = 1;
        base_ticks = now;
        return now;
    }
    if (speed == 1.0) return now;
    return base_ticks + (uint32_t)((double)(now - base_ticks) * speed);
}

uint64_t SDL_GetTicks64(void) {
    init_tools();
    if (!real_SDL_GetTicks64) return 0;
    uint64_t now = real_SDL_GetTicks64();
    if (!ticks64_init) {
        ticks64_init = 1;
        base_ticks64 = now;
        return now;
    }
    if (speed == 1.0) return now;
    return base_ticks64 + (uint64_t)((double)(now - base_ticks64) * speed);
}

uint64_t SDL_GetPerformanceCounter(void) {
    init_tools();
    if (!real_SDL_GetPerformanceCounter) return 0;
    uint64_t now = real_SDL_GetPerformanceCounter();
    if (!perf_init) {
        perf_init = 1;
        base_perf = now;
        return now;
    }
    if (speed == 1.0) return now;
    return base_perf + (uint64_t)((double)(now - base_perf) * speed);
}

FILE *fopen(const char *pathname, const char *mode) {
    char buf[640];
    const char *target = maybe_redirect_music(pathname, buf, sizeof(buf));
    return real_fopen ? real_fopen(target, mode) : NULL;
}

FILE *fopen64(const char *pathname, const char *mode) {
    char buf[640];
    const char *target = maybe_redirect_music(pathname, buf, sizeof(buf));
    return real_fopen64 ? real_fopen64(target, mode) : NULL;
}

int open(const char *pathname, int flags, ...) {
    char buf[640];
    const char *target = maybe_redirect_music(pathname, buf, sizeof(buf));
    if (!real_open) return -1;
    if (flags & O_CREAT) {
        va_list ap;
        va_start(ap, flags);
        mode_t mode = (mode_t)va_arg(ap, int);
        va_end(ap);
        return real_open(target, flags, mode);
    }
    return real_open(target, flags);
}

int open64(const char *pathname, int flags, ...) {
    char buf[640];
    const char *target = maybe_redirect_music(pathname, buf, sizeof(buf));
    if (!real_open64) return -1;
    if (flags & O_CREAT) {
        va_list ap;
        va_start(ap, flags);
        mode_t mode = (mode_t)va_arg(ap, int);
        va_end(ap);
        return real_open64(target, flags, mode);
    }
    return real_open64(target, flags);
}
