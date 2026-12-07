import assert from "node:assert/strict";
import net from "node:net";
import ModbusRTU from "modbus-serial";

const cfg = JSON.parse(process.argv[2]);

function ctrlCmd(payload) {
  return new Promise((resolve, reject) => {
    const sock = net.createConnection({ host: "127.0.0.1", port: cfg.ctrl_port }, () => {
      sock.write(JSON.stringify(payload) + "\n");
    });
    let buf = "";
    sock.on("data", (chunk) => {
      buf += chunk.toString("utf8");
      if (buf.includes("\n")) {
        sock.end();
        const res = JSON.parse(buf.trim());
        if (!res.ok) reject(new Error(res.error || "ctrl failed"));
        else resolve(res);
      }
    });
    sock.on("error", reject);
  });
}

function tcpLineExchange(port, line, timeoutMs = 1500) {
  return new Promise((resolve, reject) => {
    const sock = net.createConnection({ host: "127.0.0.1", port });
    sock.setTimeout(timeoutMs);
    let buf = "";
    sock.on("connect", () => sock.write(line));
    sock.on("data", (d) => {
      buf += d.toString("utf8");
      if (buf.includes("\r\n")) {
        sock.destroy();
        resolve(buf);
      }
    });
    sock.on("timeout", () => {
      sock.destroy();
      reject(new Error("TIMEOUT"));
    });
    sock.on("error", (err) => {
      sock.destroy();
      reject(err);
    });
  });
}

const results = [];
async function runCase(name, fn) {
  const t0 = performance.now();
  await fn();
  results.push({ name, passed: true, ms: +(performance.now() - t0).toFixed(2) });
}

// 1. Normal Modbus TCP (FC 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x0F, 0x10, CDAB float32, RO 0x02)
await runCase("modbus_tcp_normal_and_exceptions", async () => {
  const client = new ModbusRTU();
  client.setTimeout(1500);
  await client.connectTCP("127.0.0.1", { port: cfg.plc_tcp_port });
  client.setID(1);
  try {
    const hr = await client.readHoldingRegisters(0, 2);
    assert.deepEqual(hr.data, [1234, 5678]);

    const ir = await client.readInputRegisters(0, 2);
    assert.deepEqual(ir.data, [4321, 8765]);

    const coils = await client.readCoils(0, 4);
    assert.deepEqual(coils.data.slice(0, 4), [true, false, true, false]);

    const di = await client.readDiscreteInputs(0, 4);
    assert.deepEqual(di.data.slice(0, 4), [false, true, false, true]);

    await client.writeRegister(5, 4242);
    assert.deepEqual((await client.readHoldingRegisters(5, 1)).data, [4242]);

    await client.writeRegisters(6, [111, 222]);
    assert.deepEqual((await client.readHoldingRegisters(6, 2)).data, [111, 222]);

    await client.writeCoil(1, true);
    assert.equal((await client.readCoils(1, 1)).data[0], true);

    await client.writeCoils(4, [true, false, true]);
    assert.deepEqual((await client.readCoils(4, 3)).data.slice(0, 3), [true, false, true]);

    // CDAB float32 (25.5 = 0x41cc0000 -> CDAB words [0x0000, 0x41cc])
    const flt = await client.readHoldingRegisters(20, 2);
    const buf = Buffer.alloc(4);
    buf.writeUInt16BE(flt.data[1], 0);
    buf.writeUInt16BE(flt.data[0], 2);
    assert.equal(buf.readFloatBE(0), 25.5);

    // Read-only holding register 10 -> Modbus Exception 0x02 (Illegal Data Address)
    await assert.rejects(
      () => client.writeRegister(10, 123),
      (err) => err && (err.modbusCode === 2 || /Illegal data address/i.test(String(err.message)))
    );
  } finally {
    client.close(() => {});
  }
});

// 2. Modbus TCP injected protocol_error (0x06) + recovery
await runCase("modbus_tcp_protocol_error_and_recovery", async () => {
  await ctrlCmd({
    cmd: "inject_fault",
    rule: {
      id: "mb-busy",
      device_id: "plc-tcp",
      kind: "protocol_error",
      protocol_error_code: 6,
      max_triggers: 1,
    },
  });
  const client = new ModbusRTU();
  client.setTimeout(1500);
  await client.connectTCP("127.0.0.1", { port: cfg.plc_tcp_port });
  client.setID(1);
  try {
    await assert.rejects(
      () => client.readHoldingRegisters(0, 1),
      (err) => err && (err.modbusCode === 6 || /busy|exception/i.test(String(err.message)))
    );
    const recovered = await client.readHoldingRegisters(0, 1);
    assert.deepEqual(recovered.data, [1234]);
  } finally {
    client.close(() => {});
  }
});

// 3. Modbus TCP malformed response + recovery
await runCase("modbus_tcp_malformed_and_recovery", async () => {
  await ctrlCmd({
    cmd: "inject_fault",
    rule: {
      id: "mb-bad",
      device_id: "plc-tcp",
      kind: "malformed_payload",
      malformed_payload_hex: "deadbeef0102",
      max_triggers: 1,
    },
  });
  const client = new ModbusRTU();
  client.setTimeout(500);
  await client.connectTCP("127.0.0.1", { port: cfg.plc_tcp_port });
  client.setID(1);
  try {
    await assert.rejects(() => client.readHoldingRegisters(0, 1));
  } finally {
    client.close(() => {});
  }
  await ctrlCmd({ cmd: "clear_faults", device: "plc-tcp" });
  const c2 = new ModbusRTU();
  c2.setTimeout(1500);
  await c2.connectTCP("127.0.0.1", { port: cfg.plc_tcp_port });
  c2.setID(1);
  try {
    assert.deepEqual((await c2.readHoldingRegisters(0, 1)).data, [1234]);
  } finally {
    c2.close(() => {});
  }
});

// 4. Modbus TCP timeout (drop_response) + recovery
await runCase("modbus_tcp_timeout_and_recovery", async () => {
  await ctrlCmd({
    cmd: "inject_fault",
    rule: {
      id: "mb-drop",
      device_id: "plc-tcp",
      kind: "drop_response",
      max_triggers: 1,
    },
  });
  const client = new ModbusRTU();
  client.setTimeout(300);
  await client.connectTCP("127.0.0.1", { port: cfg.plc_tcp_port });
  client.setID(1);
  try {
    await assert.rejects(
      () => client.readHoldingRegisters(0, 1),
      (err) => Boolean(err && (err.errno === "ETIMEDOUT" || /Timed out|timeout/i.test(String(err.message))))
    );
    const ok = await client.readHoldingRegisters(0, 1);
    assert.deepEqual(ok.data, [1234]);
  } finally {
    client.close(() => {});
  }
});

// 5. Abrupt disconnect + OS-level connection_refused + same-port recovery
await runCase("modbus_tcp_disconnect_refuse_and_recovery", async () => {
  await ctrlCmd({
    cmd: "inject_fault",
    rule: { id: "mb-disc", device_id: "plc-tcp", kind: "disconnect", max_triggers: 1 },
  });
  const c1 = new ModbusRTU();
  c1.setTimeout(500);
  await c1.connectTCP("127.0.0.1", { port: cfg.plc_tcp_port });
  c1.setID(1);
  await assert.rejects(() => c1.readHoldingRegisters(0, 1));
  c1.close(() => {});

  // True OS ECONNREFUSED on same port
  await ctrlCmd({ cmd: "refuse", device: "plc-tcp" });
  const c2 = new ModbusRTU();
  c2.setTimeout(500);
  await assert.rejects(
    () => c2.connectTCP("127.0.0.1", { port: cfg.plc_tcp_port }),
    (err) => Boolean(err && (err.code === "ECONNREFUSED" || /ECONNREFUSED|connect/i.test(String(err.message))))
  );

  // Recover same port and verify reconnect succeeds
  await ctrlCmd({ cmd: "recover", device: "plc-tcp" });
  const c3 = new ModbusRTU();
  c3.setTimeout(1500);
  await c3.connectTCP("127.0.0.1", { port: cfg.plc_tcp_port });
  c3.setID(1);
  try {
    assert.deepEqual((await c3.readHoldingRegisters(0, 1)).data, [1234]);
  } finally {
    c3.close(() => {});
  }
});

// 6. Modbus RTU-over-TCP (CRC-16 verified by modbus-serial connectTelnet)
await runCase("modbus_rtu_over_tcp", async () => {
  const client = new ModbusRTU();
  client.setTimeout(1500);
  await client.connectTelnet("127.0.0.1", { port: cfg.plc_rtu_port });
  client.setID(2);
  try {
    const r = await client.readHoldingRegisters(0, 2);
    assert.deepEqual(r.data, [777, 888]);
    await client.writeRegister(3, 555);
    assert.deepEqual((await client.readHoldingRegisters(3, 1)).data, [555]);
  } finally {
    client.close(() => {});
  }
});

// 7. MT-SICS & Generic TCP over Node net.Socket (including ET protocol_error + recovery)
await runCase("mt_sics_and_generic_tcp", async () => {
  const s1 = await tcpLineExchange(cfg.scale_sics_port, "S\r\n");
  assert.match(s1, /S S\s+150\.25 g\r\n/);
  const t1 = await tcpLineExchange(cfg.scale_sics_port, "T\r\n");
  assert.match(t1, /T S\s+150\.25 g\r\n/);
  const s2 = await tcpLineExchange(cfg.scale_sics_port, "S\r\n");
  assert.match(s2, /S S\s+0\.00 g\r\n/);

  await ctrlCmd({
    cmd: "inject_fault",
    rule: {
      id: "sics-et",
      device_id: "scale-sics",
      kind: "protocol_error",
      protocol_error_message: "ET",
      max_triggers: 1,
    },
  });
  assert.equal(await tcpLineExchange(cfg.scale_sics_port, "S\r\n"), "ET\r\n");
  assert.match(await tcpLineExchange(cfg.scale_sics_port, "S\r\n"), /S S\s+0\.00 g\r\n/);

  assert.equal(await tcpLineExchange(cfg.sensor_tcp_port, "PING\r\n"), "PONG\r\n");
  assert.equal(await tcpLineExchange(cfg.sensor_tcp_port, "TEMP?\r\n"), "TEMP=21.5\r\n");
});

console.log(JSON.stringify({ client: "node-modbus-serial@8.0.25", node: process.version, results }, null, 2));
