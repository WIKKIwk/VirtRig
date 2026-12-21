use anyhow::{Context, Result};
use std::env;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::net::TcpStream;
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};
use tspl2::{Barcode, Font, HumanReadable, NarrowWide, Printer, Rotation, Size, Tape};

fn build_tspl_bytes(include_gap_offset: bool) -> Result<Vec<u8>> {
    let ts = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let tmp_path: PathBuf = env::temp_dir().join(format!(
        "virtrig_tspl2_client_{}_{}.tspl",
        std::process::id(),
        ts
    ));
    OpenOptions::new()
        .create(true)
        .truncate(true)
        .write(true)
        .open(&tmp_path)
        .with_context(|| format!("failed to create temp file {}", tmp_path.display()))?;

    let tape = Tape {
        width: Size::Metric(50.0),
        height: Some(Size::Metric(70.0)),
        gap: Size::Metric(3.0),
        gap_offset: if include_gap_offset {
            Some(Size::Metric(0.0))
        } else {
            None
        },
    };

    let result = (|| -> Result<Vec<u8>> {
        let mut printer = Printer::with_resolution(
            tmp_path
                .to_str()
                .context("temp path is not valid UTF-8")?,
            tape,
            203,
        )?;
        printer
            .direction(false, false)?
            .cls()?
            .rectangle(
                Size::Metric(2.0),
                Size::Metric(2.0),
                Size::Metric(48.0),
                Size::Metric(68.0),
                Size::Dots(3),
                None,
            )?
            .text(
                Size::Metric(4.0),
                Size::Metric(5.0),
                Font::Font24x32,
                Rotation::NoRotation,
                1,
                1,
                None,
                "RUST TSPL2",
            )?
            .bar(
                Size::Metric(4.0),
                Size::Metric(12.0),
                Size::Metric(42.0),
                Size::Dots(4),
            )?
            .barcode(
                Size::Metric(4.0),
                Size::Metric(16.0),
                Barcode::Barcode128,
                Size::Metric(10.0),
                HumanReadable::ReadableAlignsToLeft,
                Rotation::NoRotation,
                NarrowWide::N1W2,
                None,
                "RUST-TSPL2-OK",
            )?
            .qrcode(
                Size::Metric(14.0),
                Size::Metric(34.0),
                35,
                5,
                Rotation::NoRotation,
                None,
                "https://virtrig.invalid/rust-tspl2",
            )?
            .print(1, Some(1))?;
        drop(printer);
        fs::read(&tmp_path).context("failed to read generated TSPL2 payload")
    })();

    let _ = fs::remove_file(&tmp_path);
    result
}

fn main() -> Result<()> {
    let args: Vec<String> = env::args().collect();
    if args.len() < 3 {
        anyhow::bail!(
            "Usage:\n  virtrig_tspl2_interop dump <path> [--omit-gap-offset]\n  virtrig_tspl2_interop tcp <host:port> [--omit-gap-offset]"
        );
    }
    let omit_gap = args.iter().any(|a| a == "--omit-gap-offset");
    let bytes = build_tspl_bytes(!omit_gap)?;

    match args[1].as_str() {
        "dump" => {
            fs::write(&args[2], &bytes)
                .with_context(|| format!("failed to write {}", args[2]))?;
        }
        "tcp" => {
            let mut stream = TcpStream::connect(&args[2])
                .with_context(|| format!("failed to connect to {}", args[2]))?;
            stream.write_all(&bytes)?;
            stream.flush()?;
        }
        other => anyhow::bail!("unknown mode: {other}"),
    }
    Ok(())
}
