/*
 * Standalone C11 POSIX termios serial client (zero VirtRig headers or imports).
 *
 * Opens a virtual serial device node or symlink (e.g., VirtRig PosixPtyTransport),
 * configures raw mode + 115200 baud via standard POSIX termios APIs, exchanges
 * MT-SICS weight inquiries across repeated open/close/reconnect cycles, and exits 0
 * only if every cycle succeeds.
 */

#define _DEFAULT_SOURCE

#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <termios.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "Usage: %s <serial-device-path>\n", argv[0]);
        return 2;
    }

    const char *port_path = argv[1];
    for (int cycle = 0; cycle < 3; cycle++) {
        int fd = open(port_path, O_RDWR | O_NOCTTY);
        if (fd < 0) {
            perror("open");
            return 1;
        }

        struct termios tio;
        if (tcgetattr(fd, &tio) != 0) {
            perror("tcgetattr");
            close(fd);
            return 1;
        }
        cfmakeraw(&tio);
        cfsetispeed(&tio, B115200);
        cfsetospeed(&tio, B115200);
        tio.c_cc[VMIN] = 0;
        tio.c_cc[VTIME] = 20;
        if (tcsetattr(fd, TCSANOW, &tio) != 0) {
            perror("tcsetattr");
            close(fd);
            return 1;
        }
        tcflush(fd, TCIOFLUSH);

        const char *cmd = "S\r\n";
        if (write(fd, cmd, strlen(cmd)) != (ssize_t)strlen(cmd)) {
            perror("write");
            close(fd);
            return 1;
        }

        char buf[128];
        size_t total = 0;
        while (total < sizeof(buf) - 1) {
            ssize_t n = read(fd, buf + total, sizeof(buf) - 1 - total);
            if (n <= 0) {
                break;
            }
            total += (size_t)n;
            buf[total] = '\0';
            if (strstr(buf, "\r\n") != NULL) {
                break;
            }
        }
        close(fd);

        if (strstr(buf, "123.45 g\r\n") == NULL) {
            fprintf(stderr, "Cycle %d unexpected reply: %s\n", cycle, buf);
            return 1;
        }
    }

    printf("C11_POSIX_TERMIOS_SERIAL_OK\n");
    return 0;
}
