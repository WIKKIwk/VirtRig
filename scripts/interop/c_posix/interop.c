#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

static uint16_t modbus_crc16(const uint8_t *buf, size_t len) {
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < len; i++) {
        crc ^= buf[i];
        for (int bit = 0; bit < 8; bit++) {
            if (crc & 1) crc = (uint16_t)((crc >> 1) ^ 0xA001);
            else crc >>= 1;
        }
    }
    return crc;
}

static int parse_port(const char *json, const char *key) {
    char needle[64];
    snprintf(needle, sizeof(needle), "\"%s\":", key);
    const char *p = strstr(json, needle);
    if (!p) { fprintf(stderr, "Missing key %s\n", key); exit(2); }
    p += strlen(needle);
    while (*p == ' ') p++;
    return atoi(p);
}

static int tcp_connect(int port, int timeout_ms) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) return -1;
    struct timeval tv;
    tv.tv_sec = timeout_ms / 1000;
    tv.tv_usec = (timeout_ms % 1000) * 1000;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons((uint16_t)port);
    inet_pton(AF_INET, "127.0.0.1", &addr.sin_addr);
    if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        int saved = errno;
        close(fd);
        errno = saved;
        return -1;
    }
    return fd;
}

static void ctrl_send(int ctrl_port, const char *cmd_json) {
    int fd = tcp_connect(ctrl_port, 1500);
    if (fd < 0) { perror("ctrl connect"); exit(3); }
    char line[512];
    int n = snprintf(line, sizeof(line), "%s\n", cmd_json);
    if (send(fd, line, (size_t)n, 0) != n) { perror("ctrl send"); exit(3); }
    char resp[256] = {0};
    ssize_t r = recv(fd, resp, sizeof(resp) - 1, 0);
    close(fd);
    if (r <= 0 || !strstr(resp, "true")) {
        fprintf(stderr, "ctrl failed: %s\n", resp);
        exit(3);
    }
}

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    int ctrl_port = parse_port(argv[1], "ctrl_port");
    int tcp_port  = parse_port(argv[1], "plc_tcp_port");
    int rtu_port  = parse_port(argv[1], "plc_rtu_port");
    int sics_port = parse_port(argv[1], "scale_sics_port");

    // 1. Modbus TCP FC 0x03 (Read 2 holding registers from addr 0)
    int fd = tcp_connect(tcp_port, 1500);
    if (fd < 0) { perror("mb tcp connect"); return 10; }
    uint8_t mb_req[12] = {0x00, 0x2A, 0x00, 0x00, 0x00, 0x06, 0x01, 0x03, 0x00, 0x00, 0x00, 0x02};
    uint8_t mb_resp[64] = {0};
    if (send(fd, mb_req, sizeof(mb_req), 0) != sizeof(mb_req)) return 11;
    ssize_t n = recv(fd, mb_resp, sizeof(mb_resp), 0);
    close(fd);
    if (n != 13 || mb_resp[0] != 0x00 || mb_resp[1] != 0x2A || mb_resp[7] != 0x03) {
        fprintf(stderr, "Bad MBAP reply len=%zd\n", n);
        return 12;
    }
    uint16_t r0 = (uint16_t)((mb_resp[9] << 8) | mb_resp[10]);
    uint16_t r1 = (uint16_t)((mb_resp[11] << 8) | mb_resp[12]);
    if (r0 != 1234 || r1 != 5678) {
        fprintf(stderr, "Bad regs %u %u\n", r0, r1);
        return 13;
    }

    // 2. Modbus RTU-over-TCP FC 0x03 with independent C CRC-16 verification
    fd = tcp_connect(rtu_port, 1500);
    if (fd < 0) return 20;
    uint8_t rtu_req[8] = {0x02, 0x03, 0x00, 0x00, 0x00, 0x02, 0x00, 0x00};
    uint16_t crc = modbus_crc16(rtu_req, 6);
    rtu_req[6] = (uint8_t)(crc & 0xFF);
    rtu_req[7] = (uint8_t)((crc >> 8) & 0xFF);
    if (send(fd, rtu_req, 8, 0) != 8) return 21;
    uint8_t rtu_resp[64] = {0};
    n = recv(fd, rtu_resp, sizeof(rtu_resp), 0);
    close(fd);
    if (n != 9) { fprintf(stderr, "Bad RTU len=%zd\n", n); return 22; }
    uint16_t resp_crc = (uint16_t)(rtu_resp[7] | (rtu_resp[8] << 8));
    if (modbus_crc16(rtu_resp, 7) != resp_crc) { fprintf(stderr, "RTU CRC mismatch\n"); return 23; }
    uint16_t rr0 = (uint16_t)((rtu_resp[3] << 8) | rtu_resp[4]);
    uint16_t rr1 = (uint16_t)((rtu_resp[5] << 8) | rtu_resp[6]);
    if (rr0 != 777 || rr1 != 888) { fprintf(stderr, "Bad RTU regs %u %u\n", rr0, rr1); return 24; }

    // 3. Timeout on drop_response + ECONNREFUSED + same-port recovery
    ctrl_send(ctrl_port, "{\"cmd\":\"inject_fault\",\"rule\":{\"id\":\"c-drop\",\"device_id\":\"plc-tcp\",\"kind\":\"drop_response\",\"max_triggers\":1}}");
    fd = tcp_connect(tcp_port, 250);
    if (fd < 0) return 30;
    send(fd, mb_req, sizeof(mb_req), 0);
    n = recv(fd, mb_resp, sizeof(mb_resp), 0);
    int rec_err = errno;
    close(fd);
    if (!(n < 0 && (rec_err == EAGAIN || rec_err == EWOULDBLOCK))) {
        fprintf(stderr, "Expected SO_RCVTIMEO on drop_response, got n=%zd errno=%d\n", n, rec_err);
        return 31;
    }

    ctrl_send(ctrl_port, "{\"cmd\":\"refuse\",\"device\":\"plc-tcp\"}");
    fd = tcp_connect(tcp_port, 500);
    if (fd >= 0 || errno != ECONNREFUSED) {
        fprintf(stderr, "Expected ECONNREFUSED, got fd=%d errno=%d\n", fd, errno);
        if (fd >= 0) close(fd);
        return 32;
    }
    ctrl_send(ctrl_port, "{\"cmd\":\"recover\",\"device\":\"plc-tcp\"}");
    fd = tcp_connect(tcp_port, 1500);
    if (fd < 0) return 33;
    send(fd, mb_req, sizeof(mb_req), 0);
    n = recv(fd, mb_resp, sizeof(mb_resp), 0);
    close(fd);
    if (n != 13) return 34;

    // 4. MT-SICS scale read over POSIX socket
    fd = tcp_connect(sics_port, 1500);
    if (fd < 0) return 40;
    const char *s_cmd = "S\r\n";
    send(fd, s_cmd, strlen(s_cmd), 0);
    char s_buf[128] = {0};
    n = recv(fd, s_buf, sizeof(s_buf) - 1, 0);
    close(fd);
    if (n <= 0 || !strstr(s_buf, "150.25 g")) {
        fprintf(stderr, "Unexpected MT-SICS: %s\n", s_buf);
        return 41;
    }

    printf("C11 POSIX client PASS (4 cases: modbus_tcp, modbus_rtu_crc16, drop_timeout+ECONNREFUSED+recovery, mt_sics)\n");
    return 0;
}
