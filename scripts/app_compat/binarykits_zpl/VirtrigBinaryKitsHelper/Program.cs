// VirtRig BinaryKits.Zpl reference-renderer CLI helper (offline, pinned).
//
// Contract (invoked by BinaryKitsZplBackend via subprocess, shell=False):
//   VirtrigBinaryKitsHelper --input <zpl-file> --output-dir <dir>
//       --width-mm <mm> --height-mm <mm> --dpmm <dots-per-mm> [--pdf]
//       [--max-pages <n>] [--max-pixels <n>] [--max-total-pixels <n>]
//       [--max-output-bytes <n>] [--max-total-output-bytes <n>]
//
// Writes label-000.png[, label-000.pdf] per ^XA...^XZ label plus a
// manifest.json describing each output file. All rendering is local
// (BinaryKits.Zpl.Viewer + SkiaSharp); this program performs no network I/O.
// The --max-* budgets are enforced here, before allocating or encoding output,
// so the parent's limits apply independently inside this process too.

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

            long maxPages;
            long maxPixels;
            long maxTotalPixels;
            long maxOutputBytes;
            long maxTotalOutputBytes;
            if (!TryParseBudget(options, "--max-pages", out maxPages)
                || !TryParseBudget(options, "--max-pixels", out maxPixels)
                || !TryParseBudget(options, "--max-total-pixels", out maxTotalPixels)
                || !TryParseBudget(options, "--max-output-bytes", out maxOutputBytes)
                || !TryParseBudget(options, "--max-total-output-bytes", out maxTotalOutputBytes))
            {
                Console.Error.WriteLine("error: invalid --max-* budget value");
                return Usage();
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

                int widthPx = Convert.ToInt32(widthMm * printDensityDpmm);
                int heightPx = Convert.ToInt32(heightMm * printDensityDpmm);
                long pagePixels = (long)widthPx * heightPx;
                if (pagePixels > maxPixels)
                {
                    Console.Error.WriteLine(
                        $"error: requested raster {widthPx}x{heightPx} exceeds --max-pixels ({maxPixels})");
                    return 3;
                }

                int labelCount = 0;
                foreach (var unused in analyzeInfo.LabelInfos)
                {
                    labelCount++;
                }
                if (labelCount > maxPages)
                {
                    Console.Error.WriteLine(
                        $"error: {labelCount} labels exceed --max-pages ({maxPages})");
                    return 3;
                }

                var labels = new List<object>();
                long cumulativePixels = 0;
                long cumulativeBytes = 0;
                int index = 0;
                foreach (var labelInfo in analyzeInfo.LabelInfos)
                {
                    if (cumulativePixels + pagePixels > maxTotalPixels)
                    {
                        Console.Error.WriteLine(
                            $"error: cumulative pixels exceed --max-total-pixels ({maxTotalPixels})");
                        return 3;
                    }
                    cumulativePixels += pagePixels;

                    byte[] pngBytes = drawer.Draw(
                        labelInfo.ZplElements, widthMm, heightMm, printDensityDpmm);
                    if (pngBytes.LongLength > maxOutputBytes
                        || cumulativeBytes + pngBytes.LongLength > maxTotalOutputBytes)
                    {
                        Console.Error.WriteLine(
                            $"error: PNG output for label {index} exceeds the output byte budget");
                        return 3;
                    }
                    cumulativeBytes += pngBytes.LongLength;
                    string pngName = $"label-{index:D3}.png";
                    File.WriteAllBytes(Path.Combine(outputDir, pngName), pngBytes);

                    string pdfName = null;
                    if (wantsPdf)
                    {
                        byte[] pdfBytes = drawer.DrawPdf(
                            labelInfo.ZplElements, widthMm, heightMm, printDensityDpmm);
                        if (pdfBytes != null)
                        {
                            if (pdfBytes.LongLength > maxOutputBytes
                                || cumulativeBytes + pdfBytes.LongLength > maxTotalOutputBytes)
                            {
                                Console.Error.WriteLine(
                                    $"error: PDF output for label {index} exceeds the output byte budget");
                                return 3;
                            }
                            cumulativeBytes += pdfBytes.LongLength;
                            pdfName = $"label-{index:D3}.pdf";
                            File.WriteAllBytes(Path.Combine(outputDir, pdfName), pdfBytes);
                        }
                    }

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

        private static bool TryParseBudget(
            Dictionary<string, string> options, string key, out long value)
        {
            value = long.MaxValue;
            string raw;
            if (!options.TryGetValue(key, out raw))
            {
                return true;
            }
            return long.TryParse(raw, NumberStyles.Integer, CultureInfo.InvariantCulture, out value)
                && value > 0;
        }

        private static int Usage()
        {
            Console.Error.WriteLine(
                "usage: VirtrigBinaryKitsHelper --input <zpl> --output-dir <dir> "
                + "--width-mm <mm> --height-mm <mm> --dpmm <n> [--pdf] "
                + "[--max-pages <n>] [--max-pixels <n>] [--max-total-pixels <n>] "
                + "[--max-output-bytes <n>] [--max-total-output-bytes <n>]");
            return 2;
        }
    }
}
