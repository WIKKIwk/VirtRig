#include <arpa/inet.h>
#include <errno.h>
#include <modbus/modbus.h>
#include <netinet/in.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

static int parse_port(const char *json, const char *key) {
    char needle[64];
    snprintf(needle, sizeof(needle), "\"%s\":", key);
    const char *p = strstr(json, needle);
    if (!p) { fprintf(stderr, "Missing key %s\n", key); exit(2); }
    p += strlen(needle);
    while (*p == ' ') p++;
    return atoi(p);
}

static void ctrl_send(int ctrl_port, const char *cmd_json) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in addr = {0};
    addr.sin_family = AF_INET;
    addr.sin_port = htons((uint16_t)ctrl_port);
    inet_pton(AF_INET, "127.0.0.1", &addr.sin_addr);
    if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) { perror("ctrl connect"); exit(3); }
    char line[512];
    int n = snprintf(line, sizeof(line), "%s\n", cmd_json);
    if (send(fd, line, (size_t)n, 0) != n) { perror("ctrl send"); exit(3); }
    char resp[256] = {0};
    ssize_t r = recv(fd, resp, sizeof(resp) - 1, 0);
    close(fd);
    if (r <= 0 || !strstr(resp, "true")) { fprintf(stderr, "ctrl failed: %s\n", resp); exit(3); }
}

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    int ctrl_port = parse_port(argv[1], "ctrl_port");
    int tcp_port  = parse_port(argv[1], "plc_tcp_port");

    // 1. Normal Modbus TCP via stephane/libmodbus
    modbus_t *ctx = modbus_new_tcp("127.0.0.1", tcp_port);
    if (!ctx) return 10;
    modbus_set_slave(ctx, 1);
    modbus_set_response_timeout(ctx, 1, 500000);
    if (modbus_connect(ctx) == -1) { fprintf(stderr, "connect: %s\n", modbus_strerror(errno)); return 11; }

    uint16_t hr[2] = {0};
    if (modbus_read_registers(ctx, 0, 2, hr) != 2 || hr[0] != 1234 || hr[1] != 5678) {
        fprintf(stderr, "HR mismatch: %u %u\n", hr[0], hr[1]);
        return 12;
    }
    uint16_t ir[2] = {0};
    if (modbus_read_input_registers(ctx, 0, 2, ir) != 2 || ir[0] != 4321 || ir[1] != 8765) {
        fprintf(stderr, "IR mismatch\n");
        return 13;
    }
    uint8_t coils[4] = {0};
    if (modbus_read_bits(ctx, 0, 4, coils) != 4 || coils[0] != 1 || coils[1] != 0 || coils[2] != 1) {
        fprintf(stderr, "Coil mismatch\n");
        return 14;
    }
    if (modbus_write_register(ctx, 5, 1357) != 1) return 15;
    uint16_t single = 0;
    if (modbus_read_registers(ctx, 5, 1, &single) != 1 || single != 1357) return 16;

    // Read-only register 10 -> EMBXILADD (0x02)
    if (modbus_write_register(ctx, 10, 42) != -1 || errno != EMBXILADD) {
        fprintf(stderr, "Expected EMBXILADD, got errno=%d (%s)\n", errno, modbus_strerror(errno));
        return 17;
    }

    // 2. Protocol error 0x06 (EMBXSBUSY) + recovery
    ctrl_send(ctrl_port, "{\"cmd\":\"inject_fault\",\"rule\":{\"id\":\"c-busy\",\"device_id\":\"plc-tcp\",\"kind\":\"protocol_error\",\"protocol_error_code\":6,\"max_triggers\":1}}");
    if (modbus_read_registers(ctx, 0, 1, &single) != -1 || errno != EMBXSBUSY) {
        fprintf(stderr, "Expected EMBXSBUSY, got errno=%d (%s)\n", errno, modbus_strerror(errno));
        return 18;
    }
    if (modbus_read_registers(ctx, 0, 1, &single) != 1 || single != 1234) return 19;

    // 3. Timeout on drop_response
    modbus_set_response_timeout(ctx, 0, 250000);
    ctrl_send(ctrl_port, "{\"cmd\":\"inject_fault\",\"rule\":{\"id\":\"c-drop\",\"device_id\":\"plc-tcp\",\"kind\":\"drop_response\",\"max_triggers\":1}}");
    if (modbus_read_registers(ctx, 0, 1, &single) != -1 || errno != ETIMEDOUT) {
        fprintf(stderr, "Expected ETIMEDOUT, got errno=%d (%s)\n", errno, modbus_strerror(errno));
        return 20;
    }
    modbus_close(ctx);
    modbus_free(ctx);

    // 4. OS ECONNREFUSED + same-port recovery
    ctrl_send(ctrl_port, "{\"cmd\":\"refuse\",\"device\":\"plc-tcp\"}");
    ctx = modbus_new_tcp("127.0.0.1", tcp_port);
    modbus_set_slave(ctx, 1);
    if (modbus_connect(ctx) != -1 || errno != ECONNREFUSED) {
        fprintf(stderr, "Expected ECONNREFUSED, got errno=%d (%s)\n", errno, modbus_strerror(errno));
        return 21;
    }
    ctrl_send(ctrl_port, "{\"cmd\":\"recover\",\"device\":\"plc-tcp\"}");
    if (modbus_connect(ctx) == -1) { fprintf(stderr, "reconnect failed: %s\n", modbus_strerror(errno)); return 22; }
    if (modbus_read_registers(ctx, 0, 1, &single) != 1 || single != 1234) return 23;
    modbus_close(ctx);
    modbus_free(ctx);

    printf("C libmodbus %s PASS (4 cases: normal+EMBXILADD, EMBXSBUSY+recovery, drop_timeout, ECONNREFUSED+same-port-recovery)\n",
           LIBMODBUS_VERSION_STRING);
    return 0;
}
