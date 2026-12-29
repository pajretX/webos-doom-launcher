/*
 * pad-reader.c - Minimalistyczny, bezawaryjny czytnik evdev Gamepada dla LG webOS
 * Wyszukuje pady USB/BT w /dev/input/event*, normalizuje osie i D-Pad (EVIOCGABS)
 * i wypisuje zdarzenia jako 1-liniowy JSON na stdout dla mostka WebSocket.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <poll.h>
#include <time.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <linux/input.h>

#define BITS_PER_LONG (sizeof(long) * 8)
#define NBITS(x) ((((x)-1)/BITS_PER_LONG)+1)
#define TEST_BIT(bit, arr) ((arr[(bit)/BITS_PER_LONG] >> ((bit)%BITS_PER_LONG)) & 1)

#ifndef BTN_DPAD_UP
#define BTN_DPAD_UP    0x220
#define BTN_DPAD_DOWN  0x221
#define BTN_DPAD_LEFT  0x222
#define BTN_DPAD_RIGHT 0x223
#endif

#ifndef BTN_TL2
#define BTN_TL2        0x138
#define BTN_TR2        0x139
#endif

static long long now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (long long)ts.tv_sec * 1000LL + ts.tv_nsec / 1000000LL;
}

static int is_gamepad_fd(int fd, char *name_out, size_t name_sz) {
    unsigned long ev_bits[NBITS(EV_MAX)] = {0};
    unsigned long key_bits[NBITS(KEY_MAX)] = {0};
    unsigned long abs_bits[NBITS(ABS_MAX)] = {0};

    if (ioctl(fd, EVIOCGNAME(name_sz), name_out) < 0) {
        snprintf(name_out, name_sz, "Unknown Gamepad");
    }
    /* Ignoruj wbudowane urzadzenia LG */
    if (strstr(name_out, "LGE ") || strstr(name_out, "IoT keypad") ||
        strstr(name_out, "CHECK INPUT") || strstr(name_out, "Bluetooth-audio")) {
        return 0;
    }

    if (ioctl(fd, EVIOCGBIT(0, sizeof(ev_bits)), ev_bits) < 0) return 0;
    if (!TEST_BIT(EV_KEY, ev_bits) || !TEST_BIT(EV_ABS, ev_bits)) return 0;

    ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(key_bits)), key_bits);
    ioctl(fd, EVIOCGBIT(EV_ABS, sizeof(abs_bits)), abs_bits);

    /* Sprawdz czy ma przycisk pada (BTN_SOUTH/A = 0x130, lub BTN_JOYSTICK = 0x120) */
    if (TEST_BIT(BTN_GAMEPAD, key_bits) || TEST_BIT(BTN_JOYSTICK, key_bits)) {
        return 1;
    }
    /* Niektore kontrolery HID raportuja ABS_X + ABS_Y + ABS_HAT0X */
    if (TEST_BIT(ABS_X, abs_bits) && TEST_BIT(ABS_Y, abs_bits) && TEST_BIT(ABS_HAT0X, abs_bits)) {
        return 1;
    }
    return 0;
}

/*
 * Otwiera wezel evdev dla danego numeru eventu.
 *
 * UWAGA (LG webOS): devtmpfs na tym TV NIE odswieza wezlow /dev/input/eventN
 * po re-enumeracji pada Bluetooth. Stary inode wskazuje na usuniete urzadzenie
 * i open() zwraca ENODEV, mimo ze /sys/class/input/eventN/dev podaje aktualne
 * major:minor. Dlatego zamiast polegac na /dev/input/eventN czytamy major:minor
 * z sysfs i tworzymy wlasny wezel w /tmp (tak jak robi to libevdev/SDL).
 */
static int open_event_node(int idx, char *path_out, size_t path_sz) {
    char syspath[128];
    char devbuf[64];
    unsigned int major_n = 0, minor_n = 0;

    snprintf(syspath, sizeof(syspath), "/sys/class/input/event%d/dev", idx);
    int sfd = open(syspath, O_RDONLY);
    if (sfd < 0) return -1;
    ssize_t n = read(sfd, devbuf, sizeof(devbuf) - 1);
    close(sfd);
    if (n <= 0) return -1;
    devbuf[n] = '\0';
    if (sscanf(devbuf, "%u:%u", &major_n, &minor_n) != 2) return -1;

    /* 1) Sprobuj standardowej sciezki (dziala, gdy devtmpfs jest aktualny) */
    snprintf(path_out, path_sz, "/dev/input/event%d", idx);
    int fd = open(path_out, O_RDONLY | O_NONBLOCK);
    if (fd >= 0) return fd;

    /* 2) devtmpfs nieaktualny -> zrob wlasny wezel w /tmp */
    snprintf(path_out, path_sz, "/tmp/.padread-ev%d", idx);
    unlink(path_out);
    if (mknod(path_out, S_IFCHR | 0600, makedev(major_n, minor_n)) < 0) {
        return -1;
    }
    fd = open(path_out, O_RDONLY | O_NONBLOCK);
    if (fd < 0) {
        unlink(path_out);
        return -1;
    }
    return fd;
}

static int find_gamepad(char *name_out, size_t name_sz,
                        struct input_absinfo *abs_x, struct input_absinfo *abs_y,
                        struct input_absinfo *abs_z, struct input_absinfo *abs_rz,
                        struct input_absinfo *abs_ry) {
    char path[128];
    for (int i = 0; i < 32; i++) {
        int fd = open_event_node(i, path, sizeof(path));
        if (fd < 0) continue;

        if (is_gamepad_fd(fd, name_out, name_sz)) {
            memset(abs_x, 0, sizeof(*abs_x));
            memset(abs_y, 0, sizeof(*abs_y));
            memset(abs_z, 0, sizeof(*abs_z));
            memset(abs_rz, 0, sizeof(*abs_rz));
            memset(abs_ry, 0, sizeof(*abs_ry));
            if (ioctl(fd, EVIOCGABS(ABS_X), abs_x) < 0 || abs_x->maximum == abs_x->minimum) {
                abs_x->minimum = -32768;
                abs_x->maximum = 32767;
            }
            if (ioctl(fd, EVIOCGABS(ABS_Y), abs_y) < 0 || abs_y->maximum == abs_y->minimum) {
                abs_y->minimum = -32768;
                abs_y->maximum = 32767;
            }
            if (ioctl(fd, EVIOCGABS(ABS_Z), abs_z) < 0 || abs_z->maximum == abs_z->minimum) {
                abs_z->minimum = 0;
                abs_z->maximum = 255;
            }
            if (ioctl(fd, EVIOCGABS(ABS_RZ), abs_rz) < 0 || abs_rz->maximum == abs_rz->minimum) {
                abs_rz->minimum = 0;
                abs_rz->maximum = 65535;
            }
            if (ioctl(fd, EVIOCGABS(ABS_RY), abs_ry) < 0 || abs_ry->maximum == abs_ry->minimum) {
                abs_ry->minimum = 0;
                abs_ry->maximum = 0;
            }
            return fd;
        }
        close(fd);
        if (strncmp(path, "/tmp/.padread-ev", 16) == 0) unlink(path);
    }
    return -1;
}

static int normalize_axis(int val, const struct input_absinfo *info) {
    double center = (info->minimum + info->maximum) / 2.0;
    double half = (info->maximum - info->minimum) / 2.0;
    if (half < 1.0) return 0;
    double norm = (val - center) / half;
    if (norm < -0.55) return -1;
    if (norm > 0.55) return 1;
    return 0;
}

static int normalize_scroll_axis(int val, const struct input_absinfo *info) {
    double center = (info->minimum + info->maximum) / 2.0;
    double half = (info->maximum - info->minimum) / 2.0;
    if (half < 1.0) return 0;
    double norm = (val - center) / half;
    if (norm < -0.35) return -1;
    if (norm > 0.35) return 1;
    return 0;
}

static void emit_dir(const char *dir) {
    printf("{\"type\":\"dir\",\"dir\":\"%s\"}\n", dir);
}

static void emit_scroll(const char *dir) {
    printf("{\"type\":\"scroll\",\"dir\":\"%s\"}\n", dir);
}

static void emit_btn(const char *btn) {
    printf("{\"type\":\"btn\",\"btn\":\"%s\"}\n", btn);
}

static int raw_mode = 0;

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--raw") == 0) raw_mode = 1;
    }

    for (;;) {
        char name[128] = {0};
        struct input_absinfo abs_x, abs_y, abs_z, abs_rz, abs_ry;
        int fd = find_gamepad(name, sizeof(name), &abs_x, &abs_y, &abs_z, &abs_rz, &abs_ry);
        if (fd < 0) {
            sleep(2);
            continue;
        }

        int rstick_y_axis = ABS_RZ;
        struct input_absinfo abs_rstick_y = abs_rz;
        if (abs_ry.maximum > abs_ry.minimum) {
            rstick_y_axis = ABS_RY;
            abs_rstick_y = abs_ry;
        }

        /* Escape quotes in name just in case */
        for (char *p = name; *p; p++) {
            if (*p == '"' || *p == '\\') *p = '_';
        }
        printf("{\"type\":\"connected\",\"name\":\"%s\"}\n", name);

        int stick_dir_x = 0, stick_dir_y = 0;
        int hat_dir_x = 0, hat_dir_y = 0;
        int rstick_dir_y = 0;
        long long last_repeat_ms = 0;
        long long last_scroll_repeat_ms = 0;
        int active_dir = 0; /* 1=U, 2=D, 3=L, 4=R */

        struct pollfd pfd;
        pfd.fd = fd;
        pfd.events = POLLIN;

        int connected = 1;
        while (connected) {
            int rc = poll(&pfd, 1, 150);
            if (rc < 0) {
                if (errno == EINTR) continue;
                break;
            }

            if (pfd.revents & (POLLERR | POLLHUP | POLLNVAL)) {
                break;
            }

            if (pfd.revents & POLLIN) {
                struct input_event ev;
                while (read(fd, &ev, sizeof(ev)) == (ssize_t)sizeof(ev)) {
                    if (raw_mode && (ev.type == EV_KEY || ev.type == EV_ABS)) {
                        printf("{\"type\":\"raw\",\"evtype\":%d,\"code\":%d,\"value\":%d}\n",
                               ev.type, ev.code, ev.value);
                    }
                    if (ev.type == EV_KEY && ev.value == 1) {
                        switch (ev.code) {
                            case BTN_A: emit_btn("a"); break;
                            case BTN_B: emit_btn("b"); break;
                            case BTN_X: emit_btn("x"); break;
                            case BTN_Y: emit_btn("y"); break;
                            case BTN_TL:  emit_btn("lt"); break;
                            case BTN_TR:  emit_btn("rt"); break;
                            case BTN_TL2: emit_btn("lb"); break;
                            case BTN_TR2: emit_btn("rb"); break;
                            case BTN_DPAD_UP:    emit_dir("up"); break;
                            case BTN_DPAD_DOWN:  emit_dir("down"); break;
                            case BTN_DPAD_LEFT:  emit_dir("left"); break;
                            case BTN_DPAD_RIGHT: emit_dir("right"); break;
                            /* LB/RB NIE sa raportowane przez ten pad w trybie BT
                             * (potwierdzone empirycznie na LG OLED55CX3LA).
                             * Zamiast nich uzywamy View/Menu do przelaczania silnikow. */
                            case BTN_SELECT: emit_btn("view"); break;   /* 314 */
                            case BTN_START:  emit_btn("menu"); break;   /* 315 */
                            case BTN_MODE:   emit_btn("xbox"); break;   /* 316 */
                            case BTN_THUMBL: emit_btn("l3"); break;     /* 317 */
                            case BTN_THUMBR: emit_btn("r3"); break;     /* 318 */
                            default:
                                if (raw_mode) {
                                    printf("{\"type\":\"unmapped\",\"code\":%d}\n", ev.code);
                                }
                                break;
                        }
                    } else if (ev.type == EV_ABS) {
                        if (ev.code == ABS_HAT0X) {
                            int nd = (ev.value < 0) ? -1 : (ev.value > 0 ? 1 : 0);
                            if (nd != hat_dir_x) {
                                hat_dir_x = nd;
                                if (nd == -1) { emit_dir("left"); last_repeat_ms = now_ms() + 180; }
                                else if (nd == 1) { emit_dir("right"); last_repeat_ms = now_ms() + 180; }
                            }
                        } else if (ev.code == ABS_HAT0Y) {
                            int nd = (ev.value < 0) ? -1 : (ev.value > 0 ? 1 : 0);
                            if (nd != hat_dir_y) {
                                hat_dir_y = nd;
                                if (nd == -1) { emit_dir("up"); last_repeat_ms = now_ms() + 180; }
                                else if (nd == 1) { emit_dir("down"); last_repeat_ms = now_ms() + 180; }
                            }
                        } else if (ev.code == ABS_X) {
                            int nd = normalize_axis(ev.value, &abs_x);
                            if (nd != stick_dir_x) {
                                stick_dir_x = nd;
                                if (nd == -1) { emit_dir("left"); last_repeat_ms = now_ms() + 180; }
                                else if (nd == 1) { emit_dir("right"); last_repeat_ms = now_ms() + 180; }
                            }
                        } else if (ev.code == ABS_Y) {
                            int nd = normalize_axis(ev.value, &abs_y);
                            if (nd != stick_dir_y) {
                                stick_dir_y = nd;
                                if (nd == -1) { emit_dir("up"); last_repeat_ms = now_ms() + 180; }
                                else if (nd == 1) { emit_dir("down"); last_repeat_ms = now_ms() + 180; }
                            }
                        } else if (ev.code == rstick_y_axis) {
                            int nd = normalize_scroll_axis(ev.value, &abs_rstick_y);
                            if (nd != rstick_dir_y) {
                                rstick_dir_y = nd;
                                if (nd == -1) { emit_scroll("up"); last_scroll_repeat_ms = now_ms() + 120; }
                                else if (nd == 1) { emit_scroll("down"); last_scroll_repeat_ms = now_ms() + 120; }
                            }
                        }
                    }
                }
                if (errno != EAGAIN && errno != EWOULDBLOCK) {
                    if (errno == ENODEV) connected = 0;
                }
            }

            /* Key repeat for held stick / d-pad */
            int eff_y = hat_dir_y ? hat_dir_y : stick_dir_y;
            int eff_x = hat_dir_x ? hat_dir_x : stick_dir_x;
            active_dir = (eff_y < 0) ? 1 : (eff_y > 0) ? 2 : (eff_x < 0) ? 3 : (eff_x > 0) ? 4 : 0;

            if (active_dir != 0) {
                long long t = now_ms();
                if (t - last_repeat_ms >= 180) {
                    if (active_dir == 1) emit_dir("up");
                    else if (active_dir == 2) emit_dir("down");
                    else if (active_dir == 3) emit_dir("left");
                    else if (active_dir == 4) emit_dir("right");
                    last_repeat_ms = t;
                }
            }

            /* Continuous scroll for held right stick */
            if (rstick_dir_y != 0) {
                long long t = now_ms();
                if (t - last_scroll_repeat_ms >= 50) {
                    if (rstick_dir_y == -1) emit_scroll("up");
                    else if (rstick_dir_y == 1) emit_scroll("down");
                    last_scroll_repeat_ms = t;
                }
            }
        }

        close(fd);
        printf("{\"type\":\"disconnected\"}\n");
        sleep(1);
    }
    return 0;
}
