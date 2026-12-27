// VirtRig BinaryKits.Zpl reference-renderer CLI helper (offline, pinned).
//
// Contract (invoked by BinaryKitsZplBackend via subprocess, shell=False):
//   VirtrigBinaryKitsHelper --input <zpl-file> --output-dir <dir>
//       --width-mm <mm> --height-mm <mm> --dpmm <dots-per-mm> [--pdf]
//       [--max-input-bytes <n>] [--max-pages <n>] [--max-pixels <n>]
//       [--max-total-pixels <n>] [--max-width-px <n>] [--max-height-px <n>]
//       [--max-elements <n>] [--max-output-bytes <n>]
//       [--max-total-output-bytes <n>]
//
// Writes label-000.png[, label-000.pdf] per ^XA...^XZ label plus a
// manifest.json describing each output file. All rendering is local
// (BinaryKits.Zpl.Viewer + SkiaSharp); this program performs no network I/O.
// Input size, physical media bounds, per-axis pixel dimensions, page count,
// element count, per-page pixels, and total job pixels are all rejected before
// drawing the first label so no partial outputs are created when pre-draw
// budgets are exceeded. Output byte caps are checked before writing files, and
// the parent additionally bounds managed heap memory via DOTNET_GCHeapHardLimit.

using BinaryKits.Zpl.Viewer;
using BinaryKits.Zpl.Viewer.ElementDrawers;

using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;

namespace VirtrigBinaryKitsHelper
{
    internal static class Program
    {
        // Must match the PackageReference pin in VirtrigBinaryKitsHelper.csproj.
        private const string ViewerVersion = "1.3.1";

        // Physical bounds matching virtrig.printing.media.MediaConfig
        // (supporting both portrait and landscape effective dimensions).
        private const double MinDimensionMm = 5.0;
        private const double MaxShortSideMm = 420.0;
        private const double MaxLongSideMm = 2000.0;
        private const double MinDpmm = 2.0;
        private const double MaxDpmm = 60.0;

        // Safe defaults matching virtrig.printing.models.SecurityLimits so
        // direct CLI invocations are bounded even when --max-* flags are omitted.
        private const long DefaultMaxInputBytes = 2L * 1024 * 1024;
        private const long DefaultMaxPages = 50;
        private const long DefaultMaxPixels = 16_000_000;
        private const long DefaultMaxTotalPixels = 64_000_000;
        private const long DefaultMaxDimensionPx = 16_384;
        private const long DefaultMaxElements = 2_000;
        private const long DefaultMaxOutputBytes = DefaultMaxPixels * 4 + 1024 * 1024;
        private const long DefaultMaxTotalOutputBytes = DefaultMaxTotalPixels * 4 + 1024 * 1024;

        private static readonly byte[] PngSignature = { 0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A };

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
                || !double.IsFinite(widthMm)
                || !double.IsFinite(heightMm)
                || !double.IsFinite(dpmm)
                || widthMm <= 0 || heightMm <= 0 || dpmm <= 0)
            {
                return Usage();
            }

            if (widthMm <= MinDimensionMm || heightMm <= MinDimensionMm
                || Math.Min(widthMm, heightMm) > MaxShortSideMm
                || Math.Max(widthMm, heightMm) > MaxLongSideMm)
            {
                Console.Error.WriteLine(
                    $"error: media dimensions {widthMm}x{heightMm} mm are outside supported bounds "
                    + $"(each side > {MinDimensionMm} mm, short side <= {MaxShortSideMm} mm, long side <= {MaxLongSideMm} mm)");
                return 3;
            }

            if (dpmm <= MinDpmm || dpmm > MaxDpmm)
            {
                Console.Error.WriteLine(
                    $"error: --dpmm ({dpmm}) is outside supported bounds ({MinDpmm}, {MaxDpmm}]");
                return 3;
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

            long maxInputBytes;
            long maxPages;
            long maxPixels;
            long maxTotalPixels;
            long maxWidthPx;
            long maxHeightPx;
            long maxElements;
            long maxOutputBytes;
            long maxTotalOutputBytes;
            if (!TryParseBudget(options, "--max-input-bytes", DefaultMaxInputBytes, out maxInputBytes)
                || !TryParseBudget(options, "--max-pages", DefaultMaxPages, out maxPages)
                || !TryParseBudget(options, "--max-pixels", DefaultMaxPixels, out maxPixels)
                || !TryParseBudget(options, "--max-total-pixels", DefaultMaxTotalPixels, out maxTotalPixels)
                || !TryParseBudget(options, "--max-width-px", DefaultMaxDimensionPx, out maxWidthPx)
                || !TryParseBudget(options, "--max-height-px", DefaultMaxDimensionPx, out maxHeightPx)
                || !TryParseBudget(options, "--max-elements", DefaultMaxElements, out maxElements)
                || !TryParseBudget(options, "--max-output-bytes", DefaultMaxOutputBytes, out maxOutputBytes)
                || !TryParseBudget(options, "--max-total-output-bytes", DefaultMaxTotalOutputBytes, out maxTotalOutputBytes))
            {
                Console.Error.WriteLine("error: invalid --max-* budget value");
                return Usage();
            }

            double rawWidthPx = Math.Round(widthMm * printDensityDpmm, MidpointRounding.ToEven);
            double rawHeightPx = Math.Round(heightMm * printDensityDpmm, MidpointRounding.ToEven);
            if (rawWidthPx <= 0 || rawHeightPx <= 0
                || rawWidthPx > maxWidthPx || rawHeightPx > maxHeightPx
                || rawWidthPx > int.MaxValue || rawHeightPx > int.MaxValue)
            {
                Console.Error.WriteLine(
                    $"error: requested raster dimensions {rawWidthPx}x{rawHeightPx} px exceed "
                    + $"per-axis limits ({maxWidthPx}x{maxHeightPx} px)");
                return 3;
            }

            int widthPx = (int)rawWidthPx;
            int heightPx = (int)rawHeightPx;
            long pagePixels = (long)widthPx * heightPx;
            if (pagePixels > maxPixels)
            {
                Console.Error.WriteLine(
                    $"error: requested raster {widthPx}x{heightPx} exceeds --max-pixels ({maxPixels})");
                return 3;
            }

            try
            {
                var inputInfo = new FileInfo(inputPath);
                if (!inputInfo.Exists)
                {
                    Console.Error.WriteLine($"error: input file not found: {inputPath}");
                    return 1;
                }
                if (inputInfo.Length > maxInputBytes)
                {
                    Console.Error.WriteLine(
                        $"error: input file size {inputInfo.Length} bytes exceeds --max-input-bytes ({maxInputBytes})");
                    return 3;
                }

                string zplData = File.ReadAllText(inputPath, Encoding.UTF8);

                IPrinterStorage printerStorage = new PrinterStorage();
                var analyzer = new ZplAnalyzer(printerStorage);
                var analyzeInfo = analyzer.Analyze(zplData);

                var labelInfos = analyzeInfo.LabelInfos.ToList();
                int labelCount = labelInfos.Count;
                if (labelCount > maxPages)
                {
                    Console.Error.WriteLine(
                        $"error: {labelCount} labels exceed --max-pages ({maxPages})");
                    return 3;
                }
                if (labelCount > 0 && pagePixels > maxTotalPixels / labelCount)
                {
                    Console.Error.WriteLine(
                        $"error: {labelCount} labels x {pagePixels} pixels ({(long)labelCount * pagePixels}) "
                        + $"exceed --max-total-pixels ({maxTotalPixels})");
                    return 3;
                }
                for (int i = 0; i < labelInfos.Count; i++)
                {
                    var elems = labelInfos[i].ZplElements;
                    int elemCount = elems != null ? elems.Length : 0;
                    if (elemCount > maxElements)
                    {
                        Console.Error.WriteLine(
                            $"error: label {i} has {elemCount} elements, exceeding --max-elements ({maxElements})");
                        return 3;
                    }
                }

                Directory.CreateDirectory(outputDir);

                var drawerOptions = new DrawerOptions
                {
                    OpaqueBackground = true,
                    PdfOutput = wantsPdf,
                };
                var drawer = new ZplElementDrawer(printerStorage, drawerOptions);

                var labels = new List<object>();
                long cumulativePixels = 0;
                long cumulativeBytes = 0;
                int index = 0;
                foreach (var labelInfo in labelInfos)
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

                    int actualWidthPx = widthPx;
                    int actualHeightPx = heightPx;
                    if (TryReadPngDimensions(pngBytes, out int ihdrWidth, out int ihdrHeight))
                    {
                        actualWidthPx = ihdrWidth;
                        actualHeightPx = ihdrHeight;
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

                    labels.Add(new
                    {
                        file = pngName,
                        pdf_file = pdfName,
                        width_px = actualWidthPx,
                        height_px = actualHeightPx,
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

        private static bool TryReadPngDimensions(byte[] pngBytes, out int widthPx, out int heightPx)
        {
            widthPx = 0;
            heightPx = 0;
            if (pngBytes == null || pngBytes.Length < 24)
            {
                return false;
            }
            for (int i = 0; i < PngSignature.Length; i++)
            {
                if (pngBytes[i] != PngSignature[i])
                {
                    return false;
                }
            }
            if (pngBytes[12] != (byte)'I' || pngBytes[13] != (byte)'H'
                || pngBytes[14] != (byte)'D' || pngBytes[15] != (byte)'R')
            {
                return false;
            }
            widthPx = BinaryPrimitives.ReadInt32BigEndian(pngBytes.AsSpan(16, 4));
            heightPx = BinaryPrimitives.ReadInt32BigEndian(pngBytes.AsSpan(20, 4));
            return widthPx > 0 && heightPx > 0;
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
            Dictionary<string, string> options, string key, long defaultValue, out long value)
        {
            value = defaultValue;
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
                + "[--max-input-bytes <n>] [--max-pages <n>] [--max-pixels <n>] "
                + "[--max-total-pixels <n>] [--max-width-px <n>] [--max-height-px <n>] "
                + "[--max-elements <n>] [--max-output-bytes <n>] [--max-total-output-bytes <n>]");
            return 2;
        }
    }
}
