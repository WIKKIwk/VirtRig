import com.fazecast.jSerialComm.SerialPort;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;

public class SerialInterop {
    private static String exchange(SerialPort port, BufferedReader reader, String cmd) throws Exception {
        OutputStream out = port.getOutputStream();
        out.write(cmd.getBytes(StandardCharsets.US_ASCII));
        out.flush();
        String line = reader.readLine();
        if (line == null) {
            throw new RuntimeException("EOF waiting for reply to: " + cmd.trim());
        }
        return line;
    }

    private static SerialPort openPort(String path) {
        SerialPort port = SerialPort.getCommPort(path);
        port.setComPortParameters(115200, 8, SerialPort.ONE_STOP_BIT, SerialPort.NO_PARITY);
        port.setComPortTimeouts(SerialPort.TIMEOUT_READ_SEMI_BLOCKING, 2000, 2000);
        if (!port.openPort()) {
            throw new RuntimeException("Failed to open port: " + path);
        }
        return port;
    }

    public static void main(String[] args) throws Exception {
        if (args.length < 2) {
            System.err.println("Usage: SerialInterop <port_a> <port_b>");
            System.exit(2);
        }
        String portA = args[0];
        String portB = args[1];

        SerialPort[] discovered = SerialPort.getCommPorts();
        boolean autoDiscovered = false;
        for (SerialPort p : discovered) {
            String sysPath = p.getSystemPortPath();
            if (portA.equals(sysPath) || portB.equals(sysPath)) {
                autoDiscovered = true;
            }
        }

        for (int cycle = 1; cycle <= 3; cycle++) {
            SerialPort p = openPort(portA);
            try {
                BufferedReader reader = new BufferedReader(
                    new InputStreamReader(p.getInputStream(), StandardCharsets.US_ASCII)
                );
                String r1 = exchange(p, reader, "S\r\n");
                if (!r1.contains("123.45 g")) throw new RuntimeException("cycle " + cycle + " S mismatch: " + r1);
                String rt = exchange(p, reader, "T\r\n");
                if (!rt.contains("T S")) throw new RuntimeException("cycle " + cycle + " T mismatch: " + rt);
                String r0 = exchange(p, reader, "S\r\n");
                if (!r0.contains("0.00 g")) throw new RuntimeException("cycle " + cycle + " tared S mismatch: " + r0);
                String tac = exchange(p, reader, "TAC\r\n");
                if (!"TAC A".equals(tac)) throw new RuntimeException("cycle " + cycle + " TAC mismatch: " + tac);
                String r2 = exchange(p, reader, "S\r\n");
                if (!r2.contains("123.45 g")) throw new RuntimeException("cycle " + cycle + " restored S mismatch: " + r2);
            } finally {
                p.closePort();
            }
        }

        SerialPort pa = openPort(portA);
        SerialPort pb = openPort(portB);
        try {
            BufferedReader ra = new BufferedReader(new InputStreamReader(pa.getInputStream(), StandardCharsets.US_ASCII));
            BufferedReader rb = new BufferedReader(new InputStreamReader(pb.getInputStream(), StandardCharsets.US_ASCII));
            String sa = exchange(pa, ra, "S\r\n");
            String sb = exchange(pb, rb, "S\r\n");
            if (!sa.contains("123.45 g") || !sb.contains("77.50 g")) {
                throw new RuntimeException("isolation mismatch: a=" + sa + " b=" + sb);
            }
        } finally {
            pa.closePort();
            pb.closePort();
        }

        System.out.println(
            "JAVA_JSERIALCOMM_OK enumerated_count=" + discovered.length + " pty_auto_discovered=" + autoDiscovered
        );
    }
}
