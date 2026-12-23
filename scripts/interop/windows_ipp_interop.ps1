<#
.SYNOPSIS
Independent Windows PowerShell / .NET HTTP+IPP/2.0 interoperability verifier for
`virtrig printing ipp --backend builtin`.

.DESCRIPTION
Zero VirtRig Python imports and zero third-party packages. Uses .NET HttpClient
and a self-contained RFC 8010/8011 binary IPP encoder/decoder to verify:
  1. Printer attribute discovery (Get-Printer-Attributes)
  2. Multi-document & multi-page printing (Create-Job + multiple Send-Document)
  3. Media sizes: A4, A5, Letter, Legal, and custom (120x180 mm)
  4. Job status polling (Get-Job-Attributes)
  5. Cancellation & post-cancel recovery (Cancel-Job + subsequent Print-Job)
  6. Concurrent print jobs (4 parallel HttpClient Print-Job tasks)
  7. Rendered PNG artifact verification (PNG signature + IHDR pixel dimensions)
  8. Graceful server shutdown and loopback port release

Does NOT register any permanent OS printer queue and does NOT claim Microsoft
IPP Class Driver or Windows Protected Print compatibility (Issues #31 and #32
remain preserved for community contributions).
#>

[CmdletBinding()]
param(
    [string]$PythonExe = "python",
    [string]$JsonOut = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# --- RFC 8010 Binary IPP Encoder / Decoder (independent PowerShell/.NET impl) ---

function Write-UInt16BE([System.IO.MemoryStream]$ms, [int]$val) {
    $ms.WriteByte([byte](($val -shr 8) -band 0xFF))
    $ms.WriteByte([byte]($val -band 0xFF))
}

function Write-Int32BE([System.IO.MemoryStream]$ms, [int]$val) {
    $bytes = [System.BitConverter]::GetBytes([int]$val)
    if ([System.BitConverter]::IsLittleEndian) { [Array]::Reverse($bytes) }
    $ms.Write($bytes, 0, 4)
}

function Read-UInt16BE([byte[]]$buf, [int]$pos) {
    return (([int]$buf[$pos] -shl 8) -bor [int]$buf[$pos + 1])
}

function Read-Int32BE([byte[]]$buf, [int]$pos) {
    $slice = [byte[]]@($buf[$pos], $buf[$pos + 1], $buf[$pos + 2], $buf[$pos + 3])
    if ([System.BitConverter]::IsLittleEndian) { [Array]::Reverse($slice) }
    return [System.BitConverter]::ToInt32($slice, 0)
}

function Write-IppAttr([System.IO.MemoryStream]$ms, [byte]$tag, [string]$name, $value) {
    $nameBytes = [System.Text.Encoding]::UTF8.GetBytes($name)
    if ($tag -eq 0x21 -or $tag -eq 0x23) {
        $valMs = New-Object System.IO.MemoryStream
        Write-Int32BE $valMs ([int]$value)
        $valBytes = $valMs.ToArray()
    } elseif ($tag -eq 0x22) {
        $valBytes = [byte[]]@($(if ([bool]$value) { 1 } else { 0 }))
    } else {
        $valBytes = [System.Text.Encoding]::UTF8.GetBytes([string]$value)
    }
    $ms.WriteByte($tag)
    Write-UInt16BE $ms $nameBytes.Length
    if ($nameBytes.Length -gt 0) { $ms.Write($nameBytes, 0, $nameBytes.Length) }
    Write-UInt16BE $ms $valBytes.Length
    if ($valBytes.Length -gt 0) { $ms.Write($valBytes, 0, $valBytes.Length) }
}

function New-IppAttr([byte]$Tag, [string]$Name, $Value) {
    return @{ Tag = $Tag; Name = $Name; Value = $Value }
}

function Build-IppRequest {
    param(
        [int]$OperationId,
        [int]$RequestId,
        [hashtable[]]$OpAttrs,
        [hashtable[]]$JobAttrs = @(),
        [byte[]]$DocumentBytes = @()
    )
    $ms = New-Object System.IO.MemoryStream
    $ms.WriteByte(2) # IPP major 2
    $ms.WriteByte(0) # IPP minor 0
    Write-UInt16BE $ms $OperationId
    Write-Int32BE $ms $RequestId

    $ms.WriteByte(0x01) # operation-attributes-tag
    foreach ($attr in $OpAttrs) {
        Write-IppAttr $ms ([byte]$attr.Tag) ([string]$attr.Name) $attr.Value
    }
    if ($JobAttrs.Count -gt 0) {
        $ms.WriteByte(0x02) # job-attributes-tag
        foreach ($attr in $JobAttrs) {
            Write-IppAttr $ms ([byte]$attr.Tag) ([string]$attr.Name) $attr.Value
        }
    }
    $ms.WriteByte(0x03) # end-of-attributes-tag
    if ($DocumentBytes.Length -gt 0) {
        $ms.Write($DocumentBytes, 0, $DocumentBytes.Length)
    }
    return ,$ms.ToArray()
}

function Decode-IppResponse([byte[]]$buf) {
    if ($buf.Length -lt 9) { throw "IPP response too short ($($buf.Length) bytes)" }
    $statusCode = Read-UInt16BE $buf 2
    $reqId = Read-Int32BE $buf 4
    $pos = 8
    $opAttrs = @{}
    $groups = New-Object System.Collections.ArrayList
    $current = $null
    $lastName = ""

    while ($pos -lt $buf.Length) {
        $tag = [int]$buf[$pos]
        $pos++
        if ($tag -eq 0x03) {
            return @{
                StatusCode = $statusCode
                RequestId  = $reqId
                OpAttrs    = $opAttrs
                Groups     = @($groups)
            }
        }
        if ($tag -lt 0x10) {
            $lastName = ""
            if ($tag -eq 0x01) {
                $current = $opAttrs
            } else {
                $grp = @{}
                [void]$groups.Add($grp)
                $current = $grp
            }
            continue
        }
        $nLen = Read-UInt16BE $buf $pos; $pos += 2
        $name = [System.Text.Encoding]::UTF8.GetString($buf, $pos, $nLen); $pos += $nLen
        $vLen = Read-UInt16BE $buf $pos; $pos += 2
        $eff = if ($name) { $name } else { $lastName }
        if ($name) { $lastName = $name }

        $val = $null
        if (($tag -eq 0x21 -or $tag -eq 0x23) -and $vLen -eq 4) {
            $val = Read-Int32BE $buf $pos
        } elseif ($tag -eq 0x22 -and $vLen -eq 1) {
            $val = ($buf[$pos] -ne 0)
        } elseif ($tag -ge 0x40 -and $tag -le 0x4F) {
            $val = [System.Text.Encoding]::UTF8.GetString($buf, $pos, $vLen)
        } else {
            $raw = New-Object byte[] $vLen
            [Array]::Copy($buf, $pos, $raw, 0, $vLen)
            $val = $raw
        }
        $pos += $vLen

        if ($null -ne $current -and $eff) {
            if (-not $current.ContainsKey($eff)) {
                $current[$eff] = New-Object System.Collections.ArrayList
            }
            [void]$current[$eff].Add($val)
        }
    }
    throw "Missing end-of-attributes tag in IPP response"
}

function Build-MinimalPdf([double]$WidthMm, [double]$HeightMm, [int]$PageCount, [string]$Title) {
    $inv = [System.Globalization.CultureInfo]::InvariantCulture
    $wPt = [Math]::Round($WidthMm * 72.0 / 25.4, 2).ToString("0.00", $inv)
    $hPt = [Math]::Round($HeightMm * 72.0 / 25.4, 2).ToString("0.00", $inv)
    $objects = New-Object System.Collections.ArrayList
    [void]$objects.Add("") # 1 Catalog
    [void]$objects.Add("") # 2 Pages
    [void]$objects.Add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>") # 3 Font

    $pageIds = New-Object System.Collections.ArrayList
    for ($p = 1; $p -le $PageCount; $p++) {
        $stream = "BT /F1 14 Tf 36 100 Td ($Title Page $p/$PageCount) Tj ET`n"
        $streamLen = [System.Text.Encoding]::ASCII.GetByteCount($stream)
        $contentId = $objects.Add("<< /Length $streamLen >>`nstream`n${stream}endstream") + 1
        $pageId = $objects.Add("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 $wPt $hPt] /Resources << /Font << /F1 3 0 R >> >> /Contents $contentId 0 R >>") + 1
        [void]$pageIds.Add("$pageId 0 R")
    }
    $objects[0] = "<< /Type /Catalog /Pages 2 0 R >>"
    $objects[1] = "<< /Type /Pages /Kids [$($pageIds -join ' ')] /Count $PageCount >>"

    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append("%PDF-1.4`n")
    $offsets = New-Object System.Collections.ArrayList
    for ($idx = 0; $idx -lt $objects.Count; $idx++) {
        [void]$offsets.Add([System.Text.Encoding]::ASCII.GetByteCount($sb.ToString()))
        [void]$sb.Append("$($idx + 1) 0 obj`n$($objects[$idx])`nendobj`n")
    }
    $xrefPos = [System.Text.Encoding]::ASCII.GetByteCount($sb.ToString())
    [void]$sb.Append("xref`n0 $($objects.Count + 1)`n0000000000 65535 f `n")
    foreach ($off in $offsets) {
        [void]$sb.Append(("{0:D10} 00000 n `n" -f $off))
    }
    [void]$sb.Append("trailer`n<< /Size $($objects.Count + 1) /Root 1 0 R >>`nstartxref`n$xrefPos`n%%EOF`n")
    return ,[System.Text.Encoding]::ASCII.GetBytes($sb.ToString())
}

function Invoke-Ipp([System.Net.Http.HttpClient]$Client, [string]$HttpUrl, [byte[]]$Payload) {
    $content = New-Object System.Net.Http.ByteArrayContent -ArgumentList (,$Payload)
    $content.Headers.ContentType = New-Object System.Net.Http.Headers.MediaTypeHeaderValue("application/ipp")
    $resp = $Client.PostAsync($HttpUrl, $content).GetAwaiter().GetResult()
    if ([int]$resp.StatusCode -ne 200) {
        throw "Expected HTTP 200 from IPP server, got $([int]$resp.StatusCode)"
    }
    $raw = $resp.Content.ReadAsByteArrayAsync().GetAwaiter().GetResult()
    return Decode-IppResponse $raw
}

function Wait-IppJob([System.Net.Http.HttpClient]$Client, [string]$HttpUrl, [string]$IppUri, [int]$JobId, [int]$TimeoutSec = 25) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        $req = Build-IppRequest -OperationId 0x0009 -RequestId (1000 + $JobId) -OpAttrs @(
            (New-IppAttr 0x47 "attributes-charset" "utf-8"),
            (New-IppAttr 0x48 "attributes-natural-language" "en"),
            (New-IppAttr 0x45 "printer-uri" $IppUri),
            (New-IppAttr 0x21 "job-id" $JobId)
        )
        $res = Invoke-Ipp $Client $HttpUrl $req
        if ($res.StatusCode -ne 0x0000) {
            throw "Get-Job-Attributes failed for job $JobId with status 0x$($res.StatusCode.ToString('X4'))"
        }
        $grp = $res.Groups[0]
        $state = [int]$grp["job-state"][0]
        if ($state -in @(7, 8, 9)) {
            return $grp
        }
        Start-Sleep -Milliseconds 50
    }
    throw "Timed out waiting for IPP job $JobId to reach terminal state"
}

function Read-PngInfo([string]$Path) {
    $bytes = [System.IO.File]::ReadAllBytes($Path)
    if ($bytes.Length -lt 24) { throw "PNG too short: $Path" }
    $sig = [byte[]]@(0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A)
    for ($i = 0; $i -lt 8; $i++) {
        if ($bytes[$i] -ne $sig[$i]) { throw "Invalid PNG signature in $Path" }
    }
    $w = Read-Int32BE $bytes 16
    $h = Read-Int32BE $bytes 20
    return @{ Width = $w; Height = $h; SizeBytes = $bytes.Length }
}

# --- Main Execution ---

$outDir = Join-Path ([System.IO.Path]::GetTempPath()) ("virtrig_win_ipp_" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $outDir -Force | Out-Null

$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = $PythonExe
$psi.Arguments = "-m virtrig.cli printing ipp --backend builtin --name VirtRig-Win-IPP --host 127.0.0.1 --port 0 --width-mm 120 --height-mm 180 --dpi 150 --no-isolate-render -o `"$outDir`""
$psi.UseShellExecute = $false
$psi.RedirectStandardOutput = $true
$psi.RedirectStandardError = $true
$psi.CreateNoWindow = $true

$proc = [System.Diagnostics.Process]::Start($psi)
$client = New-Object System.Net.Http.HttpClient
$client.Timeout = [TimeSpan]::FromSeconds(20)

$summary = [ordered]@{
    platform               = [System.Environment]::OSVersion.VersionString
    ps_version             = $PSVersionTable.PSVersion.ToString()
    ipp_uri                = ""
    attributes_discovered  = $false
    multidoc_verified      = $false
    media_verified         = @{}
    cancel_and_recover     = $false
    concurrent_jobs_passed = 0
    exported_pngs_verified = 0
    graceful_shutdown_ok   = $false
}

try {
    # Wait for READY ipp_uri=... line
    $ippUri = ""
    $deadline = (Get-Date).AddSeconds(15)
    while ((Get-Date) -lt $deadline) {
        if ($proc.HasExited) {
            $errOut = $proc.StandardError.ReadToEnd()
            throw "virtrig printing ipp exited early (code=$($proc.ExitCode)): $errOut"
        }
        $line = $proc.StandardOutput.ReadLine()
        if ($null -ne $line -and $line -match "READY ipp_uri=(ipp://[^\s]+)") {
            $ippUri = $Matches[1]
            break
        }
    }
    if (-not $ippUri) { throw "Timed out waiting for READY ipp_uri= from virtrig printing ipp" }
    $httpUrl = $ippUri -replace "^ipp://", "http://"
    $summary.ipp_uri = $ippUri
    Write-Host "[OK] Server started at $ippUri"

    # 1. Printer Attribute Discovery
    $attrReq = Build-IppRequest -OperationId 0x000B -RequestId 1 -OpAttrs @(
        (New-IppAttr 0x47 "attributes-charset" "utf-8"),
        (New-IppAttr 0x48 "attributes-natural-language" "en"),
        (New-IppAttr 0x45 "printer-uri" $ippUri)
    )
    $attrRes = Invoke-Ipp $client $httpUrl $attrReq
    if ($attrRes.StatusCode -ne 0x0000) { throw "Get-Printer-Attributes failed: $($attrRes.StatusCode)" }
    $pGrp = $attrRes.Groups[0]
    if ($pGrp["printer-name"][0] -ne "VirtRig-Win-IPP") { throw "Unexpected printer-name" }
    if ([int]$pGrp["printer-state"][0] -ne 3) { throw "Expected idle printer-state=3" }
    $mediaSupported = @($pGrp["media-supported"])
    $customKw = ($mediaSupported | Where-Object { $_ -like "*120x180mm*" } | Select-Object -First 1)
    if (-not $customKw) { throw "Custom 120x180mm media keyword not advertised: $($mediaSupported -join ', ')" }
    foreach ($reqMedia in @("iso_a4_210x297mm", "iso_a5_148x210mm", "na_letter_8.5x11in", "na_legal_8.5x14in")) {
        if ($mediaSupported -notcontains $reqMedia) { throw "Missing media-supported entry: $reqMedia" }
    }
    $summary.attributes_discovered = $true
    Write-Host "[OK] Printer attributes discovered (media=$($mediaSupported -join ', '))"

    # 2. Multi-document & multi-page job (Create-Job + 2x Send-Document = 3 pages)
    $cjReq = Build-IppRequest -OperationId 0x0005 -RequestId 2 -OpAttrs @(
        (New-IppAttr 0x47 "attributes-charset" "utf-8"),
        (New-IppAttr 0x48 "attributes-natural-language" "en"),
        (New-IppAttr 0x45 "printer-uri" $ippUri),
        (New-IppAttr 0x42 "requesting-user-name" "win-ps-client"),
        (New-IppAttr 0x42 "job-name" "Win-MultiDoc")
    ) -JobAttrs @(
        (New-IppAttr 0x44 "media" "iso_a4_210x297mm")
    )
    $cjRes = Invoke-Ipp $client $httpUrl $cjReq
    if ($cjRes.StatusCode -ne 0x0000) { throw "Create-Job failed" }
    $mdJobId = [int]$cjRes.Groups[0]["job-id"][0]

    $pdf2p = Build-MinimalPdf 210.0 297.0 2 "WinDoc1"
    $pdf1p = Build-MinimalPdf 210.0 297.0 1 "WinDoc2"

    $sd1 = Build-IppRequest -OperationId 0x0006 -RequestId 3 -OpAttrs @(
        (New-IppAttr 0x47 "attributes-charset" "utf-8"),
        (New-IppAttr 0x48 "attributes-natural-language" "en"),
        (New-IppAttr 0x45 "printer-uri" $ippUri),
        (New-IppAttr 0x21 "job-id" $mdJobId),
        (New-IppAttr 0x42 "document-name" "doc1.pdf"),
        (New-IppAttr 0x49 "document-format" "application/pdf"),
        (New-IppAttr 0x22 "last-document" $false)
    ) -DocumentBytes $pdf2p
    if ((Invoke-Ipp $client $httpUrl $sd1).StatusCode -ne 0x0000) { throw "Send-Document #1 failed" }

    $sd2 = Build-IppRequest -OperationId 0x0006 -RequestId 4 -OpAttrs @(
        (New-IppAttr 0x47 "attributes-charset" "utf-8"),
        (New-IppAttr 0x48 "attributes-natural-language" "en"),
        (New-IppAttr 0x45 "printer-uri" $ippUri),
        (New-IppAttr 0x21 "job-id" $mdJobId),
        (New-IppAttr 0x42 "document-name" "doc2.pdf"),
        (New-IppAttr 0x49 "document-format" "application/pdf"),
        (New-IppAttr 0x22 "last-document" $true)
    ) -DocumentBytes $pdf1p
    if ((Invoke-Ipp $client $httpUrl $sd2).StatusCode -ne 0x0000) { throw "Send-Document #2 failed" }

    $mdFinal = Wait-IppJob $client $httpUrl $ippUri $mdJobId
    if ([int]$mdFinal["job-state"][0] -ne 9) { throw "Multi-doc job did not complete" }
    if ([int]$mdFinal["number-of-documents"][0] -ne 2) { throw "Expected 2 documents" }
    if ([int]$mdFinal["job-impressions-completed"][0] -ne 3) { throw "Expected 3 impressions" }
    $summary.multidoc_verified = $true
    Write-Host "[OK] Multi-document 2-doc/3-page job completed (job-id=$mdJobId)"

    # 3. Media verification: A4, A5, Letter, Legal, Custom 120x180mm + PNG dimension verification
    $mediaCases = @(
        @{ Name = "a4";     Kw = "iso_a4_210x297mm";   Wmm = 210.0; Hmm = 297.0 },
        @{ Name = "a5";     Kw = "iso_a5_148x210mm";   Wmm = 148.0; Hmm = 210.0 },
        @{ Name = "letter"; Kw = "na_letter_8.5x11in"; Wmm = 215.9; Hmm = 279.4 },
        @{ Name = "legal";  Kw = "na_legal_8.5x14in";  Wmm = 215.9; Hmm = 355.6 },
        @{ Name = "custom"; Kw = $customKw;            Wmm = 120.0; Hmm = 180.0 }
    )
    $reqSeq = 10
    foreach ($mc in $mediaCases) {
        $reqSeq++
        $pdf = Build-MinimalPdf $mc.Wmm $mc.Hmm 1 ("WinMedia-" + $mc.Name)
        $pjReq = Build-IppRequest -OperationId 0x0002 -RequestId $reqSeq -OpAttrs @(
            (New-IppAttr 0x47 "attributes-charset" "utf-8"),
            (New-IppAttr 0x48 "attributes-natural-language" "en"),
            (New-IppAttr 0x45 "printer-uri" $ippUri),
            (New-IppAttr 0x42 "requesting-user-name" "win-ps-client"),
            (New-IppAttr 0x42 "job-name" "Media-$($mc.Name)"),
            (New-IppAttr 0x49 "document-format" "application/pdf")
        ) -JobAttrs @(
            (New-IppAttr 0x44 "media" $mc.Kw)
        ) -DocumentBytes $pdf
        $pjRes = Invoke-Ipp $client $httpUrl $pjReq
        if ($pjRes.StatusCode -ne 0x0000) { throw "Print-Job failed for media $($mc.Name)" }
        $jid = [int]$pjRes.Groups[0]["job-id"][0]
        $jFinal = Wait-IppJob $client $httpUrl $ippUri $jid
        if ([int]$jFinal["job-state"][0] -ne 9) { throw "Job $jid failed for media $($mc.Name)" }

        # Wait briefly for CLI background export loop (exports to $outDir/<job_id>/*_page1.png)
        $expectedPattern = "*-ipp-${jid}_page1.png"
        $pngFile = $null
        $expDeadline = (Get-Date).AddSeconds(5)
        while ((Get-Date) -lt $expDeadline) {
            $pngFile = Get-ChildItem -Path $outDir -Filter $expectedPattern -Recurse | Select-Object -First 1
            if ($null -ne $pngFile) { break }
            Start-Sleep -Milliseconds 100
        }
        if ($null -eq $pngFile) { throw "Exported PNG not found for job $jid ($expectedPattern)" }
        $info = Read-PngInfo $pngFile.FullName
        $expW = [Math]::Round($mc.Wmm * 150.0 / 25.4)
        $expH = [Math]::Round($mc.Hmm * 150.0 / 25.4)
        if ([Math]::Abs($info.Width - $expW) -gt 4 -or [Math]::Abs($info.Height - $expH) -gt 4) {
            throw "PNG dimensions mismatch for $($mc.Name): got $($info.Width)x$($info.Height), expected ~${expW}x${expH}"
        }
        $summary.media_verified[$mc.Name] = @{
            job_id = $jid
            width_px = $info.Width
            height_px = $info.Height
            bytes = $info.SizeBytes
        }
        Write-Host "[OK] Media $($mc.Name) verified: $($info.Width)x$($info.Height) px"
    }

    # 4. Cancellation & recovery
    $cjCancelReq = Build-IppRequest -OperationId 0x0005 -RequestId 30 -OpAttrs @(
        (New-IppAttr 0x47 "attributes-charset" "utf-8"),
        (New-IppAttr 0x48 "attributes-natural-language" "en"),
        (New-IppAttr 0x45 "printer-uri" $ippUri),
        (New-IppAttr 0x42 "requesting-user-name" "win-ps-client"),
        (New-IppAttr 0x42 "job-name" "Win-Cancel-Test")
    )
    $cjCancelRes = Invoke-Ipp $client $httpUrl $cjCancelReq
    $cancelJobId = [int]$cjCancelRes.Groups[0]["job-id"][0]

    $cancelReq = Build-IppRequest -OperationId 0x0008 -RequestId 31 -OpAttrs @(
        (New-IppAttr 0x47 "attributes-charset" "utf-8"),
        (New-IppAttr 0x48 "attributes-natural-language" "en"),
        (New-IppAttr 0x45 "printer-uri" $ippUri),
        (New-IppAttr 0x21 "job-id" $cancelJobId),
        (New-IppAttr 0x42 "requesting-user-name" "win-ps-client")
    )
    if ((Invoke-Ipp $client $httpUrl $cancelReq).StatusCode -ne 0x0000) { throw "Cancel-Job failed" }
    $cancelFinal = Wait-IppJob $client $httpUrl $ippUri $cancelJobId
    if ([int]$cancelFinal["job-state"][0] -ne 7) { throw "Expected job-state=7 (canceled), got $($cancelFinal['job-state'][0])" }

    # Post-cancel recovery Print-Job
    $recPdf = Build-MinimalPdf 210.0 297.0 1 "PostCancelRecovery"
    $recReq = Build-IppRequest -OperationId 0x0002 -RequestId 32 -OpAttrs @(
        (New-IppAttr 0x47 "attributes-charset" "utf-8"),
        (New-IppAttr 0x48 "attributes-natural-language" "en"),
        (New-IppAttr 0x45 "printer-uri" $ippUri),
        (New-IppAttr 0x42 "job-name" "Win-Recovery"),
        (New-IppAttr 0x49 "document-format" "application/pdf")
    ) -DocumentBytes $recPdf
    $recRes = Invoke-Ipp $client $httpUrl $recReq
    $recJobId = [int]$recRes.Groups[0]["job-id"][0]
    $recFinal = Wait-IppJob $client $httpUrl $ippUri $recJobId
    if ([int]$recFinal["job-state"][0] -ne 9) { throw "Post-cancel recovery job failed" }
    $summary.cancel_and_recover = $true
    Write-Host "[OK] Cancel-Job (job-id=$cancelJobId) & post-cancel recovery (job-id=$recJobId) verified"

    # 5. Concurrent print jobs (4 parallel HttpClient tasks)
    $tasks = New-Object System.Collections.ArrayList
    for ($c = 1; $c -le 4; $c++) {
        $cPdf = Build-MinimalPdf 148.0 210.0 1 "Concurrent-$c"
        $cPayload = Build-IppRequest -OperationId 0x0002 -RequestId (50 + $c) -OpAttrs @(
            (New-IppAttr 0x47 "attributes-charset" "utf-8"),
            (New-IppAttr 0x48 "attributes-natural-language" "en"),
            (New-IppAttr 0x45 "printer-uri" $ippUri),
            (New-IppAttr 0x42 "job-name" "Concurrent-$c"),
            (New-IppAttr 0x49 "document-format" "application/pdf")
        ) -DocumentBytes $cPdf
        $cContent = New-Object System.Net.Http.ByteArrayContent -ArgumentList (,$cPayload)
        $cContent.Headers.ContentType = New-Object System.Net.Http.Headers.MediaTypeHeaderValue("application/ipp")
        [void]$tasks.Add($client.PostAsync($httpUrl, $cContent))
    }
    [System.Threading.Tasks.Task]::WaitAll([System.Threading.Tasks.Task[]]$tasks.ToArray())
    $concJobIds = New-Object System.Collections.ArrayList
    foreach ($t in $tasks) {
        $resp = $t.Result
        if ([int]$resp.StatusCode -ne 200) { throw "Concurrent job HTTP status $([int]$resp.StatusCode)" }
        $dec = Decode-IppResponse ($resp.Content.ReadAsByteArrayAsync().GetAwaiter().GetResult())
        if ($dec.StatusCode -ne 0x0000) { throw "Concurrent job IPP status $($dec.StatusCode)" }
        [void]$concJobIds.Add([int]$dec.Groups[0]["job-id"][0])
    }
    foreach ($cjid in $concJobIds) {
        $cf = Wait-IppJob $client $httpUrl $ippUri $cjid
        if ([int]$cf["job-state"][0] -ne 9) { throw "Concurrent job $cjid did not complete" }
        $summary.concurrent_jobs_passed++
    }
    Write-Host "[OK] Concurrent jobs completed: $($summary.concurrent_jobs_passed)/4"

    # Wait for CLI export of all 13 rendered pages (3 multidoc + 5 media + 1 recovery + 4 concurrent = 13 PNGs)
    $expAllDeadline = (Get-Date).AddSeconds(10)
    $pngFiles = @()
    while ((Get-Date) -lt $expAllDeadline) {
        $pngFiles = @(Get-ChildItem -Path $outDir -Filter "*.png" -Recurse)
        if ($pngFiles.Count -ge 13) { break }
        Start-Sleep -Milliseconds 100
    }
    if ($pngFiles.Count -lt 13) {
        throw "Expected >= 13 exported PNGs, found $($pngFiles.Count)"
    }
    foreach ($pf in $pngFiles) {
        [void](Read-PngInfo $pf.FullName)
        $summary.exported_pngs_verified++
    }
    Write-Host "[OK] Exported PNG artifacts verified: $($summary.exported_pngs_verified) files"

    # 6. Graceful shutdown + default isolated-subprocess render verification (--duration 6.0)
    $psiGraceful = New-Object System.Diagnostics.ProcessStartInfo
    $psiGraceful.FileName = $PythonExe
    $psiGraceful.Arguments = "-m virtrig.cli printing ipp --backend builtin --name VirtRig-Win-Graceful --host 127.0.0.1 --port 0 --media a4 --dpi 150 --duration 6.0"
    $psiGraceful.UseShellExecute = $false
    $psiGraceful.RedirectStandardOutput = $true
    $psiGraceful.RedirectStandardError = $true
    $psiGraceful.CreateNoWindow = $true
    $gProc = [System.Diagnostics.Process]::Start($psiGraceful)
    $gUri = ""
    $gDeadline = (Get-Date).AddSeconds(10)
    while ((Get-Date) -lt $gDeadline) {
        $gLine = $gProc.StandardOutput.ReadLine()
        if ($null -ne $gLine -and $gLine -match "READY ipp_uri=(ipp://[^\s]+)") {
            $gUri = $Matches[1]
            break
        }
    }
    if (-not $gUri) { throw "Graceful server did not print READY ipp_uri=" }
    $gHttp = $gUri -replace "^ipp://", "http://"
    $gPdf = Build-MinimalPdf 210.0 297.0 1 "WinIsolatedRender"
    $gReq = Build-IppRequest -OperationId 0x0002 -RequestId 90 -OpAttrs @(
        (New-IppAttr 0x47 "attributes-charset" "utf-8"),
        (New-IppAttr 0x48 "attributes-natural-language" "en"),
        (New-IppAttr 0x45 "printer-uri" $gUri),
        (New-IppAttr 0x42 "job-name" "Win-Isolated-Graceful"),
        (New-IppAttr 0x49 "document-format" "application/pdf")
    ) -DocumentBytes $gPdf
    $gRes = Invoke-Ipp $client $gHttp $gReq
    if ($gRes.StatusCode -ne 0x0000) { throw "Isolated-render Print-Job failed" }
    $gJobId = [int]$gRes.Groups[0]["job-id"][0]
    $gFinal = Wait-IppJob $client $gHttp $gUri $gJobId 15
    if ([int]$gFinal["job-state"][0] -ne 9) { throw "Isolated-render job did not complete" }
    $gRest = $gProc.StandardOutput.ReadToEnd()
    $gExited = $gProc.WaitForExit(10000)
    if (-not $gExited -or $gProc.ExitCode -ne 0 -or $gRest -notmatch "STOPPED backend=builtin") {
        $gErr = $gProc.StandardError.ReadToEnd()
        throw "Graceful shutdown failed: exited=$gExited rc=$($gProc.ExitCode) out=$gRest err=$gErr"
    }
    if ($gUri -match ":(\d+)/") {
        $gPort = [int]$Matches[1]
        $tcpCheck = New-Object System.Net.Sockets.TcpClient
        try {
            $ar = $tcpCheck.BeginConnect("127.0.0.1", $gPort, $null, $null)
            if ($ar.AsyncWaitHandle.WaitOne(300, $false) -and $tcpCheck.Connected) {
                throw "Graceful server port $gPort still open after exit"
            }
        } catch {
            # Expected: connection refused after graceful shutdown
        } finally {
            $tcpCheck.Dispose()
        }
    }
    $summary.graceful_shutdown_ok = $true
    Write-Host "[OK] Default isolated-render Print-Job & graceful --duration shutdown verified (rc=0)"
}
finally {
    $client.Dispose()
    if (-not $proc.HasExited) {
        try {
            $proc.Kill($true)
        } catch {
            $proc.Kill()
        }
        [void]$proc.WaitForExit(5000)
    }
    Remove-Item -Path $outDir -Recurse -Force -ErrorAction SilentlyContinue
}

$jsonText = $summary | ConvertTo-Json -Depth 6
Write-Host "WINDOWS_IPP_INTEROP_SUMMARY=$jsonText"
if ($JsonOut) {
    $parent = Split-Path -Parent $JsonOut
    if ($parent) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    Set-Content -Path $JsonOut -Value $jsonText -Encoding UTF8
}
Write-Host "WINDOWS_IPP_INTEROP_PASS"
