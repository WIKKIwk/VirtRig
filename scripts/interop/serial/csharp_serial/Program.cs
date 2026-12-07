using System.IO.Ports;
using System.Text;

if (args.Length < 2)
{
    Console.Error.WriteLine("Usage: CSharpSerialInterop <port_a> <port_b>");
    return 2;
}

string portA = args[0];
string portB = args[1];

string[] discovered = SerialPort.GetPortNames();
bool autoDiscovered = discovered.Any(p => p == portA || p == portB);

static string Exchange(SerialPort p, string cmd)
{
    p.Write(cmd);
    string line = p.ReadLine();
    return line;
}

for (int cycle = 1; cycle <= 3; cycle++)
{
    using var p = new SerialPort(portA, 115200, Parity.None, 8, StopBits.One)
    {
        NewLine = "\r\n",
        ReadTimeout = 2000,
        WriteTimeout = 2000,
        Encoding = Encoding.ASCII,
    };
    p.Open();

    string r1 = Exchange(p, "S\r\n");
    if (!r1.Contains("123.45 g")) throw new Exception($"cycle {cycle} S mismatch: {r1}");
    string rt = Exchange(p, "T\r\n");
    if (!rt.Contains("T S")) throw new Exception($"cycle {cycle} T mismatch: {rt}");
    string r0 = Exchange(p, "S\r\n");
    if (!r0.Contains("0.00 g")) throw new Exception($"cycle {cycle} tared S mismatch: {r0}");
    string tac = Exchange(p, "TAC\r\n");
    if (tac != "TAC A") throw new Exception($"cycle {cycle} TAC mismatch: {tac}");
    string r2 = Exchange(p, "S\r\n");
    if (!r2.Contains("123.45 g")) throw new Exception($"cycle {cycle} restored S mismatch: {r2}");
}

using (var pa = new SerialPort(portA, 115200) { NewLine = "\r\n", ReadTimeout = 2000 })
using (var pb = new SerialPort(portB, 115200) { NewLine = "\r\n", ReadTimeout = 2000 })
{
    pa.Open();
    pb.Open();
    string ra = Exchange(pa, "S\r\n");
    string rb = Exchange(pb, "S\r\n");
    if (!ra.Contains("123.45 g") || !rb.Contains("77.50 g"))
        throw new Exception($"isolation mismatch: a={ra} b={rb}");
}

Console.WriteLine($"CSHARP_SYSTEM_IO_PORTS_OK enumerated_count={discovered.Length} pty_auto_discovered={autoDiscovered}");
return 0;
