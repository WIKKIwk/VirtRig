# Vendor-neutral ASCII barcode scanner

The [profile](../../examples/profiles/barcode_scanner.yaml) uses generic TCP
with CRLF framing. Run `virtrig run examples/profiles/barcode_scanner.yaml`
from the repository root. Connect to 127.0.0.1:9101 and send each command
with a CRLF terminator. Responses also end in CRLF.

| Command | Response / effect |
| --- | --- |
| `STATUS?` | `STATUS=READY SCANS=0` initially |
| `TRIGGER` | `BARCODE=0001234567890 SCANS=1` initially; increments the count |
| `SET CODE A` / `SET CODE B` | `ACK`; selects a synthetic barcode |
| `NO_READ` | `NOREAD`; no scan increment |
| `RESET` | `ACK`; restores initial state |
| Other command | `ERR UNKNOWN_CMD` |

Only a valid `TRIGGER` in the second request slot loses its response once.
The request still increments the count. Check status before retrying,
because another trigger increments it again. The slot counts requests,
including status queries, rather than trigger commands.

On Linux/macOS, to use a local pseudo-terminal instead of TCP, replace the
profile's transport block with:

```yaml
transport: { type: pty }
```

See the [POSIX PTY setup and limitations](SERIAL.md#21-posix-pseudo-terminals-ptyopenpty-ttysetraw--verified).
An explicit PTY path may be needed because normal serial-port enumeration
does not necessarily list it. This simulation does not emulate USB HID
keyboard-wedge mode, vendor-specific binary protocols, or electrical serial
behavior.
