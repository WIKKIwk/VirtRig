// Pure-BCL C# / .NET 8 thermal printing client for VirtRig Virtual Printing Lab.
// Exercises ZPL II, TSPL2, and ESC/POS over real loopback TCP sockets with
// zero third-party NuGet dependencies (Apache-2.0).

using System.Net.Sockets;
using System.Text;
using System.Text.Json;

static byte[] TcpRoundTrip(int port, byte[] payload, int expectBytes)
{
    using var client = new TcpClient();
    client.Connect("127.0.0.1", port);
    client.ReceiveTimeout = 4000;
    client.SendTimeout = 4000;
    using var stream = client.GetStream();
    stream.Write(payload, 0, payload.Length);
    stream.Flush();
    if (expectBytes <= 0)
    {
        return Array.Empty<byte>();
    }
    var ms = new MemoryStream();
    var buf = new byte[256];
    while (ms.Length < expectBytes)
    {
        int n = stream.Read(buf, 0, buf.Length);
        if (n <= 0)
        {
            break;
        }
        ms.Write(buf, 0, n);
    }
    return ms.ToArray();
}

static (string PaperOut, string Paused) ParseZplHs(byte[] raw)
{
    var text = Encoding.ASCII.GetString(raw).Trim();
    var lines = text.Split(new[] { "\r\n", "\n" }, StringSplitOptions.RemoveEmptyEntries);
    if (lines.Length < 2)
    {
        throw new InvalidOperationException($"Unexpected ~HS reply: {text}");
    }
    var l1 = lines[0].Trim('\x02', '\x03', ' ');
    var fields = l1.Split(',');
    if (fields.Length < 6)
    {
        throw new InvalidOperationException($"Malformed ~HS line 1: {l1}");
    }
    return (fields[1], fields[2]);
}

static byte[] BuildEscPosReceipt(string lotId)
{
    using var ms = new MemoryStream();
    var qrUrl = Encoding.ASCII.GetBytes($"https://virtrig.invalid/esc/{lotId}");
    int qrLen = qrUrl.Length + 3;
    ms.Write(new byte[] { 0x1B, 0x40 });
    ms.Write(new byte[] { 0x1B, 0x61, 0x01 });
    ms.Write(new byte[] { 0x1B, 0x45, 0x01 });
    ms.Write(Encoding.ASCII.GetBytes("VIRTRIG XLANG RECEIPT\n"));
    ms.Write(new byte[] { 0x1B, 0x45, 0x00 });
    ms.Write(new byte[] { 0x1B, 0x61, 0x00 });
    ms.Write(Encoding.ASCII.GetBytes($"Lot: {lotId}\nStatus: VERIFIED\n"));
    ms.Write(new byte[] { 0x1B, 0x61, 0x01 });
    ms.Write(new byte[] { 0x1D, 0x28, 0x6B, 0x03, 0x00, 0x31, 0x43, 0x05 });
    ms.Write(new byte[]
    {
        0x1D, 0x28, 0x6B, (byte)(qrLen & 0xFF), (byte)((qrLen >> 8) & 0xFF), 0x31, 0x50, 0x30
    });
    ms.Write(qrUrl);
    ms.Write(new byte[] { 0x1D, 0x28, 0x6B, 0x03, 0x00, 0x31, 0x51, 0x30 });
    ms.Write(Encoding.ASCII.GetBytes("\n\n"));
    ms.Write(new byte[] { 0x1D, 0x56, 0x00 });
    return ms.ToArray();
}

var flags = new Dictionary<string, string>();
for (int i = 0; i < args.Length; i++)
{
    if (args[i].StartsWith("--", StringComparison.Ordinal) && i + 1 < args.Length)
    {
        flags[args[i]] = args[++i];
    }
}

int zplPort = int.Parse(flags.GetValueOrDefault("--zpl-port", "0"));
int tsplPort = int.Parse(flags.GetValueOrDefault("--tspl-port", "0"));
int escPort = int.Parse(flags.GetValueOrDefault("--escpos-port", "0"));
string lotId = flags.GetValueOrDefault("--lot-id", "XLANG-2026-001");
string mode = flags.GetValueOrDefault("--mode", "normal");

string zplHi = "";
string zplPaperOut = "";
string zplPaused = "";
int tsplStatus = 0;
int escStatus = 0;
int escPaper = 0;
bool refused = false;

switch (mode)
{
    case "normal":
    {
        var hi = TcpRoundTrip(zplPort, Encoding.ASCII.GetBytes("~HI"), 10);
        zplHi = Encoding.ASCII.GetString(hi).Trim('\x02', '\x03', '\r', '\n', ' ');

        var hs = TcpRoundTrip(zplPort, Encoding.ASCII.GetBytes("~HS"), 60);
        (zplPaperOut, zplPaused) = ParseZplHs(hs);
        if (zplPaperOut != "0" || zplPaused != "0")
        {
            throw new InvalidOperationException($"ZPL not ready: paper={zplPaperOut} paused={zplPaused}");
        }

        string zpl =
            $"^XA^PW400^LL560\r\n" +
            $"^FO16,16^GB368,528,2^FS\r\n" +
            $"^FO28,32^A0N,24,24^FDLOT {lotId}^FS\r\n" +
            $"^FO28,110^BY2,2,80^BCN,80,Y,N,N^FD{lotId}^FS\r\n" +
            $"^FO120,250^BQN,2,5^FDQA,https://virtrig.invalid/zpl/{lotId}^FS\r\n" +
            $"^XZ\r\n";
        TcpRoundTrip(zplPort, Encoding.ASCII.GetBytes(zpl), 0);

        var tSt = TcpRoundTrip(tsplPort, new byte[] { 0x1B, (byte)'!', (byte)'?' }, 1);
        if (tSt.Length < 1 || tSt[0] != 0x00)
        {
            throw new InvalidOperationException("TSPL not ready");
        }
        tsplStatus = tSt[0];

        string tspl =
            $"SIZE 100 mm,150 mm\r\nGAP 3 mm,0 mm\r\nDIRECTION 1,0\r\nCLS\r\n" +
            $"BOX 20,20,780,1180,4\r\n" +
            $"CIRCLE 640,40,96,6\r\n" +
            $"ELLIPSE 40,760,220,90,6\r\n" +
            $"DIAGONAL 40,880,740,940,4\r\n" +
            $"TEXT 40,40,\"4\",0,1,1,\"SHIP {lotId}\"\r\n" +
            $"BARCODE 60,200,\"128\",120,1,0,3,3,\"SHIP-{lotId}\"\r\n" +
            $"QRCODE 80,440,M,6,A,0,\"https://virtrig.invalid/tspl/{lotId}\"\r\n" +
            $"DMATRIX 460,440,220,220,x6,r0,\"DM-{lotId}\"\r\n" +
            $"PRINT 1,1\r\n";
        TcpRoundTrip(tsplPort, Encoding.ASCII.GetBytes(tspl), 0);

        var eSt = TcpRoundTrip(escPort, new byte[] { 0x10, 0x04, 0x01 }, 1);
        if (eSt.Length < 1 || (eSt[0] & 0x08) != 0)
        {
            throw new InvalidOperationException("ESC/POS printer offline");
        }
        escStatus = eSt[0];
        TcpRoundTrip(escPort, BuildEscPosReceipt(lotId), 0);
        break;
    }
    case "fault-check":
    {
        var hs = TcpRoundTrip(zplPort, Encoding.ASCII.GetBytes("~HS"), 60);
        (zplPaperOut, zplPaused) = ParseZplHs(hs);
        var tSt = TcpRoundTrip(tsplPort, new byte[] { 0x1B, (byte)'!', (byte)'?' }, 1);
        tsplStatus = tSt[0];
        var eP = TcpRoundTrip(escPort, new byte[] { 0x10, 0x04, 0x04 }, 1);
        escPaper = eP[0];
        break;
    }
    case "recover":
    {
        TcpRoundTrip(zplPort, Encoding.ASCII.GetBytes("~JA~PS"), 0);
        Thread.Sleep(50);
        var hs = TcpRoundTrip(zplPort, Encoding.ASCII.GetBytes("~HS"), 60);
        (zplPaperOut, zplPaused) = ParseZplHs(hs);
        if (zplPaused != "0")
        {
            throw new InvalidOperationException("ZPL still paused after ~PS");
        }
        break;
    }
    case "refused-check":
    {
        try
        {
            TcpRoundTrip(zplPort, Encoding.ASCII.GetBytes("~HS"), 60);
            throw new InvalidOperationException("Expected connection refusal while printer offline");
        }
        catch (SocketException)
        {
            refused = true;
        }
        break;
    }
    case "interrupted":
    {
        TcpRoundTrip(zplPort, Encoding.ASCII.GetBytes("^XA^FO10,10^A0N,20,20^FDTRUNCATED"), 0);
        Thread.Sleep(50);
        string rec = $"^XA^PW400^LL560^FO28,40^A0N,24,24^FDRECOVERED-{lotId}^FS^XZ\r\n";
        TcpRoundTrip(zplPort, Encoding.ASCII.GetBytes(rec), 0);
        break;
    }
    default:
        throw new ArgumentException($"Unknown mode: {mode}");
}

Console.WriteLine(JsonSerializer.Serialize(new
{
    language = "dotnet",
    mode,
    lot_id = lotId,
    zpl_hi = zplHi,
    zpl_paper_out = zplPaperOut,
    zpl_paused = zplPaused,
    tspl_status = tsplStatus,
    esc_status = escStatus,
    esc_paper = escPaper,
    refused,
}));
