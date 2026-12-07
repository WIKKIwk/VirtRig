use std::env;
use std::io::{BufRead, BufReader, Write};
use std::time::Duration;

fn exchange(port: &mut dyn serialport::SerialPort, cmd: &[u8]) -> Result<String, String> {
    port.write_all(cmd).map_err(|e| format!("write failed: {e}"))?;
    port.flush().map_err(|e| format!("flush failed: {e}"))?;
    let mut reader = BufReader::new(port);
    let mut line = String::new();
    reader
        .read_line(&mut line)
        .map_err(|e| format!("read_line failed: {e}"))?;
    Ok(line)
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 3 {
        eprintln!("Usage: virtrig-interop-serial-rust <port_a> <port_b>");
        std::process::exit(2);
    }
    let port_a = &args[1];
    let port_b = &args[2];

    let ports = serialport::available_ports().unwrap_or_default();
    let auto_discovered = ports
        .iter()
        .any(|p| p.port_name == *port_a || p.port_name == *port_b);

    for cycle in 1..=3 {
        let mut p = serialport::new(port_a, 115_200)
            .timeout(Duration::from_secs(2))
            .open()
            .unwrap_or_else(|e| panic!("cycle {cycle} open {port_a} failed: {e}"));

        let s1 = exchange(p.as_mut(), b"S\r\n").expect("S failed");
        assert!(s1.contains("123.45 g\r\n"), "unexpected S: {s1:?}");

        let t = exchange(p.as_mut(), b"T\r\n").expect("T failed");
        assert!(t.contains("T S"), "unexpected T: {t:?}");

        let s0 = exchange(p.as_mut(), b"S\r\n").expect("tared S failed");
        assert!(s0.contains("0.00 g\r\n"), "unexpected tared S: {s0:?}");

        let tac = exchange(p.as_mut(), b"TAC\r\n").expect("TAC failed");
        assert_eq!(tac, "TAC A\r\n", "unexpected TAC: {tac:?}");

        let s2 = exchange(p.as_mut(), b"S\r\n").expect("restored S failed");
        assert!(s2.contains("123.45 g\r\n"), "unexpected restored S: {s2:?}");
    }

    let mut pa = serialport::new(port_a, 115_200)
        .timeout(Duration::from_secs(2))
        .open()
        .expect("open port_a failed");
    let mut pb = serialport::new(port_b, 115_200)
        .timeout(Duration::from_secs(2))
        .open()
        .expect("open port_b failed");

    let ra = exchange(pa.as_mut(), b"S\r\n").expect("port_a S failed");
    let rb = exchange(pb.as_mut(), b"S\r\n").expect("port_b S failed");
    assert!(ra.contains("123.45 g\r\n"), "port_a mismatch: {ra:?}");
    assert!(rb.contains("77.50 g\r\n"), "port_b mismatch: {rb:?}");

    println!(
        "RUST_SERIALPORT_OK enumerated_count={} pty_auto_discovered={}",
        ports.len(),
        auto_discovered
    );
}
