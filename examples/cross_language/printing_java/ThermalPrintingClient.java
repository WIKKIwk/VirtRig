// Pure-stdlib Java (JDK 17+) thermal printing client for VirtRig Virtual Printing Lab.
// Exercises ZPL II, TSPL2, and ESC/POS over real loopback TCP sockets with
// zero external dependencies (Apache-2.0).

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;

public final class ThermalPrintingClient {

    private static byte[] tcpRoundTrip(int port, byte[] payload, int expectBytes) throws Exception {
        try (Socket sock = new Socket()) {
            sock.connect(new InetSocketAddress("127.0.0.1", port), 3000);
            sock.setSoTimeout(4000);
            OutputStream out = sock.getOutputStream();
            out.write(payload);
            out.flush();
            if (expectBytes <= 0) {
                return new byte[0];
            }
            InputStream in = sock.getInputStream();
            ByteArrayOutputStream buf = new ByteArrayOutputStream();
            byte[] tmp = new byte[256];
            while (buf.size() < expectBytes) {
                int n = in.read(tmp);
                if (n <= 0) {
                    break;
                }
                buf.write(tmp, 0, n);
            }
            return buf.toByteArray();
        }
    }

    private static String[] parseZplHs(byte[] raw) {
        String text = new String(raw, StandardCharsets.US_ASCII).trim();
        String[] lines = text.split("\\r?\\n");
        if (lines.length < 2) {
            throw new IllegalStateException("Unexpected ~HS reply: " + text);
        }
        String l1 = lines[0].replace("\u0002", "").replace("\u0003", "").trim();
        String[] fields = l1.split(",");
        if (fields.length < 6) {
            throw new IllegalStateException("Malformed ~HS line 1: " + l1);
        }
        return new String[] { fields[1], fields[2] };
    }

    private static byte[] buildEscPosReceipt(String lotId) throws Exception {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        byte[] qrUrl = ("https://virtrig.invalid/esc/" + lotId).getBytes(StandardCharsets.US_ASCII);
        int qrLen = qrUrl.length + 3;
        b.write(new byte[] { 0x1B, 0x40 });
        b.write(new byte[] { 0x1B, 0x61, 0x01 });
        b.write(new byte[] { 0x1B, 0x45, 0x01 });
        b.write("VIRTRIG XLANG RECEIPT\n".getBytes(StandardCharsets.US_ASCII));
        b.write(new byte[] { 0x1B, 0x45, 0x00 });
        b.write(new byte[] { 0x1B, 0x61, 0x00 });
        b.write(("Lot: " + lotId + "\nStatus: VERIFIED\n").getBytes(StandardCharsets.US_ASCII));
        b.write(new byte[] { 0x1B, 0x61, 0x01 });
        b.write(new byte[] { 0x1D, 0x28, 0x6B, 0x03, 0x00, 0x31, 0x43, 0x05 });
        b.write(new byte[] {
            0x1D, 0x28, 0x6B, (byte) (qrLen & 0xFF), (byte) ((qrLen >> 8) & 0xFF), 0x31, 0x50, 0x30
        });
        b.write(qrUrl);
        b.write(new byte[] { 0x1D, 0x28, 0x6B, 0x03, 0x00, 0x31, 0x51, 0x30 });
        b.write("\n\n".getBytes(StandardCharsets.US_ASCII));
        b.write(new byte[] { 0x1D, 0x56, 0x00 });
        return b.toByteArray();
    }

    private static String jsonEscape(String s) {
        return s.replace("\\", "\\\\").replace("\"", "\\\"");
    }

    public static void main(String[] args) throws Exception {
        Map<String, String> flags = new HashMap<>();
        for (int i = 0; i < args.length; i++) {
            if (args[i].startsWith("--") && i + 1 < args.length) {
                flags.put(args[i], args[++i]);
            }
        }
        int zplPort = Integer.parseInt(flags.getOrDefault("--zpl-port", "0"));
        int tsplPort = Integer.parseInt(flags.getOrDefault("--tspl-port", "0"));
        int escPort = Integer.parseInt(flags.getOrDefault("--escpos-port", "0"));
        String lotId = flags.getOrDefault("--lot-id", "XLANG-2026-001");
        String mode = flags.getOrDefault("--mode", "normal");

        String zplHi = "";
        String zplPaperOut = "";
        String zplPaused = "";
        int tsplStatus = 0;
        int escStatus = 0;
        int escPaper = 0;
        boolean refused = false;

        switch (mode) {
            case "normal" -> {
                byte[] hi = tcpRoundTrip(zplPort, "~HI".getBytes(StandardCharsets.US_ASCII), 10);
                zplHi = new String(hi, StandardCharsets.US_ASCII)
                    .replace("\u0002", "")
                    .replace("\u0003", "")
                    .trim();

                byte[] hs = tcpRoundTrip(zplPort, "~HS".getBytes(StandardCharsets.US_ASCII), 60);
                String[] hsVals = parseZplHs(hs);
                zplPaperOut = hsVals[0];
                zplPaused = hsVals[1];
                if (!"0".equals(zplPaperOut) || !"0".equals(zplPaused)) {
                    throw new IllegalStateException("ZPL not ready: paper=" + zplPaperOut + " paused=" + zplPaused);
                }

                String zpl =
                    "^XA^PW400^LL560\r\n" +
                    "^FO16,16^GB368,528,2^FS\r\n" +
                    "^FO28,32^A0N,24,24^FDLOT " + lotId + "^FS\r\n" +
                    "^FO28,110^BY2,2,80^BCN,80,Y,N,N^FD" + lotId + "^FS\r\n" +
                    "^FO120,250^BQN,2,5^FDQA,https://virtrig.invalid/zpl/" + lotId + "^FS\r\n" +
                    "^XZ\r\n";
                tcpRoundTrip(zplPort, zpl.getBytes(StandardCharsets.US_ASCII), 0);

                byte[] tSt = tcpRoundTrip(tsplPort, new byte[] { 0x1B, '!', '?' }, 1);
                if (tSt.length < 1 || (tSt[0] & 0xFF) != 0x00) {
                    throw new IllegalStateException("TSPL not ready");
                }
                tsplStatus = tSt[0] & 0xFF;

                String tspl =
                    "SIZE 100 mm,150 mm\r\nGAP 3 mm,0 mm\r\nDIRECTION 1,0\r\nCLS\r\n" +
                    "BOX 20,20,780,1180,4\r\n" +
                    "CIRCLE 640,40,96,6\r\n" +
                    "ELLIPSE 40,760,220,90,6\r\n" +
                    "DIAGONAL 40,880,740,940,4\r\n" +
                    "TEXT 40,40,\"4\",0,1,1,\"SHIP " + lotId + "\"\r\n" +
                    "BARCODE 60,200,\"128\",120,1,0,3,3,\"SHIP-" + lotId + "\"\r\n" +
                    "QRCODE 80,440,M,6,A,0,\"https://virtrig.invalid/tspl/" + lotId + "\"\r\n" +
                    "DMATRIX 460,440,220,220,x6,r0,\"DM-" + lotId + "\"\r\n" +
                    "PRINT 1,1\r\n";
                tcpRoundTrip(tsplPort, tspl.getBytes(StandardCharsets.US_ASCII), 0);

                byte[] eSt = tcpRoundTrip(escPort, new byte[] { 0x10, 0x04, 0x01 }, 1);
                if (eSt.length < 1 || (eSt[0] & 0x08) != 0) {
                    throw new IllegalStateException("ESC/POS printer offline");
                }
                escStatus = eSt[0] & 0xFF;
                tcpRoundTrip(escPort, buildEscPosReceipt(lotId), 0);
            }
            case "fault-check" -> {
                byte[] hs = tcpRoundTrip(zplPort, "~HS".getBytes(StandardCharsets.US_ASCII), 60);
                String[] hsVals = parseZplHs(hs);
                zplPaperOut = hsVals[0];
                zplPaused = hsVals[1];

                byte[] tSt = tcpRoundTrip(tsplPort, new byte[] { 0x1B, '!', '?' }, 1);
                tsplStatus = tSt[0] & 0xFF;

                byte[] eP = tcpRoundTrip(escPort, new byte[] { 0x10, 0x04, 0x04 }, 1);
                escPaper = eP[0] & 0xFF;
            }
            case "recover" -> {
                tcpRoundTrip(zplPort, "~JA~PS".getBytes(StandardCharsets.US_ASCII), 0);
                Thread.sleep(50);
                byte[] hs = tcpRoundTrip(zplPort, "~HS".getBytes(StandardCharsets.US_ASCII), 60);
                String[] hsVals = parseZplHs(hs);
                zplPaperOut = hsVals[0];
                zplPaused = hsVals[1];
                if (!"0".equals(zplPaused)) {
                    throw new IllegalStateException("ZPL still paused after ~PS");
                }
            }
            case "refused-check" -> {
                try {
                    tcpRoundTrip(zplPort, "~HS".getBytes(StandardCharsets.US_ASCII), 60);
                    throw new IllegalStateException("Expected connection refusal while printer offline");
                } catch (java.io.IOException expected) {
                    refused = true;
                }
            }
            case "interrupted" -> {
                tcpRoundTrip(zplPort, "^XA^FO10,10^A0N,20,20^FDTRUNCATED".getBytes(StandardCharsets.US_ASCII), 0);
                Thread.sleep(50);
                String rec = "^XA^PW400^LL560^FO28,40^A0N,24,24^FDRECOVERED-" + lotId + "^FS^XZ\r\n";
                tcpRoundTrip(zplPort, rec.getBytes(StandardCharsets.US_ASCII), 0);
            }
            default -> throw new IllegalArgumentException("Unknown mode: " + mode);
        }

        System.out.printf(
            "{\"language\":\"java\",\"mode\":\"%s\",\"lot_id\":\"%s\",\"zpl_hi\":\"%s\"," +
            "\"zpl_paper_out\":\"%s\",\"zpl_paused\":\"%s\",\"tspl_status\":%d," +
            "\"esc_status\":%d,\"esc_paper\":%d,\"refused\":%b}%n",
            jsonEscape(mode), jsonEscape(lotId), jsonEscape(zplHi),
            jsonEscape(zplPaperOut), jsonEscape(zplPaused), tsplStatus, escStatus, escPaper, refused
        );
    }
}
