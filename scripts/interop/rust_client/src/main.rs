use std::env;
use std::net::SocketAddr;
use std::time::{Duration, Instant};
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};
use tokio::net::TcpStream;
use tokio::time::timeout;
use tokio_modbus::prelude::*;

async fn ctrl_cmd(ctrl_port: u16, json_line: &str) -> Result<(), Box<dyn std::error::Error>> {
    let mut stream = TcpStream::connect(("127.0.0.1", ctrl_port)).await?;
    stream.write_all(json_line.as_bytes()).await?;
    stream.write_all(b"\n").await?;
    let mut reader = BufReader::new(stream);
    let mut resp = String::new();
    reader.read_line(&mut resp).await?;
    assert!(resp.contains("\"ok\": true") || resp.contains("\"ok\":true"), "ctrl failed: {resp}");
    Ok(())
}

fn parse_u16_field(json: &str, key: &str) -> u16 {
    let needle = format!("\"{key}\":");
    let start = json.find(&needle).expect("missing key") + needle.len();
    let rest = json[start..].trim_start();
    let end = rest.find(|c: char| !c.is_ascii_digit()).unwrap_or(rest.len());
    rest[..end].parse().expect("invalid port")
}

async fn line_exchange(port: u16, req: &str) -> Result<String, Box<dyn std::error::Error>> {
    let mut stream = TcpStream::connect(("127.0.0.1", port)).await?;
    stream.write_all(req.as_bytes()).await?;
    let mut reader = BufReader::new(stream);
    let mut line = String::new();
    timeout(Duration::from_secs(2), reader.read_line(&mut line)).await??;
    Ok(line)
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let raw_cfg = env::args().nth(1).expect("expected endpoints JSON arg");
    let ctrl_port = parse_u16_field(&raw_cfg, "ctrl_port");
    let plc_port = parse_u16_field(&raw_cfg, "plc_tcp_port");
    let scale_port = parse_u16_field(&raw_cfg, "scale_sics_port");
    let sensor_port = parse_u16_field(&raw_cfg, "sensor_tcp_port");
    let plc_addr: SocketAddr = format!("127.0.0.1:{plc_port}").parse()?;

    let mut summary: Vec<String> = Vec::new();

    // 1. Normal Modbus TCP operations + read-only exception 0x02 + CDAB float32
    let t0 = Instant::now();
    {
        let mut ctx = tcp::connect_slave(plc_addr, Slave(1)).await?;
        let hr = ctx.read_holding_registers(0, 2).await??;
        assert_eq!(hr, vec![1234, 5678]);

        let ir = ctx.read_input_registers(0, 2).await??;
        assert_eq!(ir, vec![4321, 8765]);

        let coils = ctx.read_coils(0, 4).await??;
        assert_eq!(&coils[..4], &[true, false, true, false]);

        let di = ctx.read_discrete_inputs(0, 4).await??;
        assert_eq!(&di[..4], &[false, true, false, true]);

        ctx.write_single_register(4, 31337).await??;
        assert_eq!(ctx.read_holding_registers(4, 1).await??, vec![31337]);

        ctx.write_multiple_registers(6, &[101, 202]).await??;
        assert_eq!(ctx.read_holding_registers(6, 2).await??, vec![101, 202]);

        ctx.write_single_coil(1, true).await??;
        assert_eq!(ctx.read_coils(1, 1).await??[0], true);

        ctx.write_multiple_coils(4, &[true, false, true]).await??;
        assert_eq!(&ctx.read_coils(4, 3).await??[..3], &[true, false, true]);

        // CDAB float32 25.5
        let words = ctx.read_holding_registers(20, 2).await??;
        let bits: u32 = ((words[1] as u32) << 16) | (words[0] as u32);
        assert_eq!(f32::from_bits(bits), 25.5_f32);

        // Read-only register 10 -> ExceptionCode::IllegalDataAddress (0x02)
        let ro_res = ctx.write_single_register(10, 55).await?;
        assert!(matches!(ro_res, Err(ExceptionCode::IllegalDataAddress)), "got: {ro_res:?}");
    }
    summary.push(format!("modbus_tcp_normal_and_exceptions:PASS ({:.2}ms)", t0.elapsed().as_secs_f64() * 1000.0));

    // 2. Protocol error (0x06 ServerDeviceBusy) + automatic recovery
    let t0 = Instant::now();
    {
        ctrl_cmd(
            ctrl_port,
            r#"{"cmd":"inject_fault","rule":{"id":"rust-busy","device_id":"plc-tcp","kind":"protocol_error","protocol_error_code":6,"max_triggers":1}}"#,
        )
        .await?;
        let mut ctx = tcp::connect_slave(plc_addr, Slave(1)).await?;
        let ex = ctx.read_holding_registers(0, 1).await?;
        assert!(matches!(ex, Err(ExceptionCode::ServerDeviceBusy)), "expected 0x06, got {ex:?}");
        let ok = ctx.read_holding_registers(0, 1).await??;
        assert_eq!(ok, vec![1234]);
    }
    summary.push(format!("modbus_tcp_protocol_error_and_recovery:PASS ({:.2}ms)", t0.elapsed().as_secs_f64() * 1000.0));

    // 3. Malformed payload + recovery
    let t0 = Instant::now();
    {
        ctrl_cmd(
            ctrl_port,
            r#"{"cmd":"inject_fault","rule":{"id":"rust-bad","device_id":"plc-tcp","kind":"malformed_payload","malformed_payload_hex":"deadbeef0102","max_triggers":1}}"#,
        )
        .await?;
        let mut ctx = tcp::connect_slave(plc_addr, Slave(1)).await?;
        let bad = timeout(Duration::from_millis(400), ctx.read_holding_registers(0, 1)).await;
        assert!(bad.is_err() || bad.unwrap().is_err(), "expected malformed error/timeout");
        ctrl_cmd(ctrl_port, r#"{"cmd":"clear_faults","device":"plc-tcp"}"#).await?;
        let mut ctx2 = tcp::connect_slave(plc_addr, Slave(1)).await?;
        assert_eq!(ctx2.read_holding_registers(0, 1).await??, vec![1234]);
    }
    summary.push(format!("modbus_tcp_malformed_and_recovery:PASS ({:.2}ms)", t0.elapsed().as_secs_f64() * 1000.0));

    // 4. Timeout (drop_response) + recovery
    let t0 = Instant::now();
    {
        ctrl_cmd(
            ctrl_port,
            r#"{"cmd":"inject_fault","rule":{"id":"rust-drop","device_id":"plc-tcp","kind":"drop_response","max_triggers":1}}"#,
        )
        .await?;
        let mut ctx = tcp::connect_slave(plc_addr, Slave(1)).await?;
        let timed = timeout(Duration::from_millis(300), ctx.read_holding_registers(0, 1)).await;
        assert!(timed.is_err(), "expected client timeout on drop_response");
        // Reconnect cleanly after timeout
        let mut ctx2 = tcp::connect_slave(plc_addr, Slave(1)).await?;
        assert_eq!(ctx2.read_holding_registers(0, 1).await??, vec![1234]);
    }
    summary.push(format!("modbus_tcp_timeout_and_recovery:PASS ({:.2}ms)", t0.elapsed().as_secs_f64() * 1000.0));

    // 5. Abrupt disconnect + OS connection_refused + same-port recovery
    let t0 = Instant::now();
    {
        ctrl_cmd(
            ctrl_port,
            r#"{"cmd":"inject_fault","rule":{"id":"rust-disc","device_id":"plc-tcp","kind":"disconnect","max_triggers":1}}"#,
        )
        .await?;
        let mut ctx = tcp::connect_slave(plc_addr, Slave(1)).await?;
        assert!(ctx.read_holding_registers(0, 1).await.is_err());

        ctrl_cmd(ctrl_port, r#"{"cmd":"refuse","device":"plc-tcp"}"#).await?;
        let ref_err = tcp::connect_slave(plc_addr, Slave(1)).await;
        assert!(ref_err.is_err(), "expected OS ECONNREFUSED");

        ctrl_cmd(ctrl_port, r#"{"cmd":"recover","device":"plc-tcp"}"#).await?;
        let mut ctx2 = tcp::connect_slave(plc_addr, Slave(1)).await?;
        assert_eq!(ctx2.read_holding_registers(0, 1).await??, vec![1234]);
    }
    summary.push(format!("modbus_tcp_disconnect_refuse_and_recovery:PASS ({:.2}ms)", t0.elapsed().as_secs_f64() * 1000.0));

    // 6. MT-SICS & Generic TCP over Tokio TcpStream
    let t0 = Instant::now();
    {
        let s1 = line_exchange(scale_port, "S\r\n").await?;
        assert!(s1.contains("150.25 g"), "unexpected MT-SICS reply: {s1:?}");
        let p1 = line_exchange(sensor_port, "PING\r\n").await?;
        assert_eq!(p1, "PONG\r\n");
        let t1 = line_exchange(sensor_port, "TEMP?\r\n").await?;
        assert_eq!(t1, "TEMP=21.5\r\n");
    }
    summary.push(format!("mt_sics_and_generic_tcp:PASS ({:.2}ms)", t0.elapsed().as_secs_f64() * 1000.0));

    println!("RUST tokio-modbus PASS ({} cases):", summary.len());
    for line in summary {
        println!("  - {line}");
    }
    Ok(())
}
