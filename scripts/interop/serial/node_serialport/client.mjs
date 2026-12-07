import { SerialPort } from "serialport";
import { ReadlineParser } from "@serialport/parser-readline";

function openPort(path) {
  return new Promise((resolve, reject) => {
    const port = new SerialPort({ path, baudRate: 115200, autoOpen: false });
    port.open((err) => (err ? reject(err) : resolve(port)));
  });
}

function closePort(port) {
  return new Promise((resolve, reject) => {
    port.close((err) => (err ? reject(err) : resolve()));
  });
}

function exchange(port, parser, cmd) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`Timeout on ${cmd.trim()}`)), 2000);
    parser.once("data", (line) => {
      clearTimeout(timer);
      resolve(line);
    });
    port.write(cmd, (err) => {
      if (err) {
        clearTimeout(timer);
        reject(err);
      }
    });
  });
}

async function main() {
  const [portA, portB] = process.argv.slice(2);
  if (!portA || !portB) {
    console.error("Usage: node client.mjs <port_a> <port_b>");
    process.exit(2);
  }

  const listed = await SerialPort.list();
  const autoDiscovered = listed.some((p) => p.path === portA || p.path === portB);

  for (let cycle = 1; cycle <= 3; cycle++) {
    const port = await openPort(portA);
    const parser = port.pipe(new ReadlineParser({ delimiter: "\r\n" }));
    try {
      const r1 = await exchange(port, parser, "S\r\n");
      if (!r1.includes("123.45 g")) throw new Error(`cycle ${cycle} S mismatch: ${r1}`);
      const rt = await exchange(port, parser, "T\r\n");
      if (!rt.includes("T S")) throw new Error(`cycle ${cycle} T mismatch: ${rt}`);
      const r0 = await exchange(port, parser, "S\r\n");
      if (!r0.includes("0.00 g")) throw new Error(`cycle ${cycle} tared S mismatch: ${r0}`);
      const tac = await exchange(port, parser, "TAC\r\n");
      if (tac !== "TAC A") throw new Error(`cycle ${cycle} TAC mismatch: ${tac}`);
      const r2 = await exchange(port, parser, "S\r\n");
      if (!r2.includes("123.45 g")) throw new Error(`cycle ${cycle} restored S mismatch: ${r2}`);
    } finally {
      await closePort(port);
    }
  }

  const pa = await openPort(portA);
  const pb = await openPort(portB);
  const parserA = pa.pipe(new ReadlineParser({ delimiter: "\r\n" }));
  const parserB = pb.pipe(new ReadlineParser({ delimiter: "\r\n" }));
  try {
    const ra = await exchange(pa, parserA, "S\r\n");
    const rb = await exchange(pb, parserB, "S\r\n");
    if (!ra.includes("123.45 g")) throw new Error(`port_a mismatch: ${ra}`);
    if (!rb.includes("77.50 g")) throw new Error(`port_b mismatch: ${rb}`);
  } finally {
    await closePort(pa);
    await closePort(pb);
  }

  console.log(
    `NODE_SERIALPORT_OK enumerated_count=${listed.length} pty_auto_discovered=${autoDiscovered}`
  );
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
