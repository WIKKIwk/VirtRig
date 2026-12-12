// VirtRig BinaryKits.Zpl reference-renderer CLI helper (offline, pinned).
//
// Contract (invoked by BinaryKitsZplBackend via subprocess, shell=False):
//   VirtrigBinaryKitsHelper --input <zpl-file> --output-dir <dir>
//       --width-mm <mm> --height-mm <mm> --dpmm <dots-per-mm> [--pdf]
//
// Writes label-000.png[, label-000.pdf] per ^XA...^XZ label plus a
// manifest.json describing each output file. All rendering is local
// (BinaryKits.Zpl.Viewer + SkiaSharp); this program performs no network I/O.

using BinaryKits.Zpl.Viewer;
using BinaryKits.Zpl.Viewer.ElementDrawers;

using SkiaSharp;

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.Json;

namespace VirtrigBinaryKitsHelper
{
    internal static class Program
    {
        // Must match the PackageReference pin in VirtrigBinaryKitsHelper.csproj.
        private const string ViewerVersion = "1.3.1";

        private static int Main(string[] args)
        {
            var options = new Dictionary<string, string>();
            var flags = new HashSet<string>();
            for (int i = 0; i < args.Length; i++)
            {
                string arg = args[i];
                if (arg == "--pdf")
                {
                    flags.Add(arg);
                }
                else if (arg.StartsWith("--", StringComparison.Ordinal) && i + 1 < args.Length)
                {
                    options[arg] = args[++i];
                }
                else
                {
                    Console.Error.WriteLine($"error: unexpected argument '{arg}'");
                    return Usage();
                }
            }

            string inputPath;
            string outputDir;
            double widthMm;
            double heightMm;
            double dpmm;
            if (!options.TryGetValue("--input", out inputPath)
                || !options.TryGetValue("--output-dir", out outputDir)
                || !TryParseDouble(options, "--width-mm", out widthMm)
                || !TryParseDouble(options, "--height-mm", out heightMm)
                || !TryParseDouble(options, "--dpmm", out dpmm)
                || widthMm <= 0 || heightMm <= 0 || dpmm <= 0)
            {
                return Usage();
            }

            bool wantsPdf = flags.Contains("--pdf");
            // Upstream Draw() takes an integer print density; round exactly the
            // way Convert.ToInt32(double) does in the upstream drawer.
            int printDensityDpmm = Convert.ToInt32(dpmm);
            if (printDensityDpmm <= 0)
            {
                Console.Error.WriteLine("error: --dpmm rounds to zero dots per millimeter");
                return 2;
            }

            try
            {
                string zplData = File.ReadAllText(inputPath, Encoding.UTF8);
                Directory.CreateDirectory(outputDir);

                IPrinterStorage printerStorage = new PrinterStorage();
                var drawerOptions = new DrawerOptions
                {
                    OpaqueBackground = true,
                    PdfOutput = wantsPdf,
                };
                var drawer = new ZplElementDrawer(printerStorage, drawerOptions);
                var analyzer = new ZplAnalyzer(printerStorage);
                var analyzeInfo = analyzer.Analyze(zplData);

                var labels = new List<object>();
                int index = 0;
                foreach (var labelInfo in analyzeInfo.LabelInfos)
                {
                    byte[] pngBytes = drawer.Draw(
                        labelInfo.ZplElements, widthMm, heightMm, printDensityDpmm);
                    string pngName = $"label-{index:D3}.png";
                    File.WriteAllBytes(Path.Combine(outputDir, pngName), pngBytes);

                    string pdfName = null;
                    if (wantsPdf)
                    {
                        byte[] pdfBytes = drawer.DrawPdf(
                            labelInfo.ZplElements, widthMm, heightMm, printDensityDpmm);
                        if (pdfBytes != null)
                        {
                            pdfName = $"label-{index:D3}.pdf";
                            File.WriteAllBytes(Path.Combine(outputDir, pdfName), pdfBytes);
                        }
                    }

                    int widthPx = Convert.ToInt32(widthMm * printDensityDpmm);
                    int heightPx = Convert.ToInt32(heightMm * printDensityDpmm);
                    using (SKBitmap bitmap = SKBitmap.Decode(pngBytes))
                    {
                        if (bitmap != null)
                        {
                            widthPx = bitmap.Width;
                            heightPx = bitmap.Height;
                        }
                    }

                    labels.Add(new
                    {
                        file = pngName,
                        pdf_file = pdfName,
                        width_px = widthPx,
                        height_px = heightPx,
                    });
                    index++;
                }

                var manifest = new
                {
                    viewer_version = ViewerVersion,
                    width_mm = widthMm,
                    height_mm = heightMm,
                    dpmm = printDensityDpmm,
                    labels,
                };
                string manifestJson = JsonSerializer.Serialize(manifest, new JsonSerializerOptions
                {
                    WriteIndented = true,
                });
                File.WriteAllText(
                    Path.Combine(outputDir, "manifest.json"),
                    manifestJson,
                    new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
                return 0;
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine($"error: {ex.Message}");
                return 1;
            }
        }

        private static bool TryParseDouble(
            Dictionary<string, string> options, string key, out double value)
        {
            value = 0;
            string raw;
            return options.TryGetValue(key, out raw)
                && double.TryParse(raw, NumberStyles.Float, CultureInfo.InvariantCulture, out value);
        }

        private static int Usage()
        {
            Console.Error.WriteLine(
                "usage: VirtrigBinaryKitsHelper --input <zpl> --output-dir <dir> "
                + "--width-mm <mm> --height-mm <mm> --dpmm <n> [--pdf]");
            return 2;
        }
    }
}
