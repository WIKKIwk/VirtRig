// Pure-stdlib Go thermal printing client for VirtRig Virtual Printing Lab.
// Exercises ZPL II, TSPL2, and ESC/POS over real loopback TCP sockets with
// zero external dependencies (Apache-2.0).
package main

import (
	"bytes"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net"
	"os"
	"strings"
	"time"
)

type Result struct {
	Language    string `json:"language"`
	Mode        string `json:"mode"`
	LotID       string `json:"lot_id"`
	ZplHi       string `json:"zpl_hi,omitempty"`
	ZplPaperOut string `json:"zpl_paper_out,omitempty"`
	ZplPaused   string `json:"zpl_paused,omitempty"`
	TsplStatus  int    `json:"tspl_status"`
	EscStatus   int    `json:"esc_status"`
	EscPaper    int    `json:"esc_paper,omitempty"`
	Refused     bool   `json:"refused,omitempty"`
}

func tcpRoundTrip(port int, payload []byte, expectBytes int) ([]byte, error) {
	conn, err := net.DialTimeout("tcp", fmt.Sprintf("127.0.0.1:%d", port), 3*time.Second)
	if err != nil {
		return nil, err
	}
	defer conn.Close()
	_ = conn.SetDeadline(time.Now().Add(4 * time.Second))
	if _, err := conn.Write(payload); err != nil {
		return nil, err
	}
	if expectBytes <= 0 {
		return nil, nil
	}
	out := make([]byte, 0, expectBytes)
	tmp := make([]byte, 256)
	for len(out) < expectBytes {
		n, err := conn.Read(tmp)
		if n > 0 {
			out = append(out, tmp[:n]...)
		}
		if err == io.EOF {
			break
		}
		if err != nil {
			if len(out) > 0 {
				break
			}
			return nil, err
		}
	}
	return out, nil
}

func parseZplHs(raw []byte) (paperOut string, paused string, err error) {
	lines := strings.Split(strings.TrimSpace(string(raw)), "\n")
	if len(lines) < 2 {
		return "", "", fmt.Errorf("unexpected ~HS reply: %q", string(raw))
	}
	l1 := strings.Trim(strings.TrimSpace(lines[0]), "\x02\x03")
	fields := strings.Split(l1, ",")
	if len(fields) < 6 {
		return "", "", fmt.Errorf("malformed ~HS line 1: %q", l1)
	}
	return fields[1], fields[2], nil
}

func buildEscPosReceipt(lotID string) []byte {
	var b bytes.Buffer
	qrURL := []byte(fmt.Sprintf("https://virtrig.invalid/esc/%s", lotID))
	qrLen := len(qrURL) + 3
	b.Write([]byte{0x1B, 0x40})             // ESC @ init
	b.Write([]byte{0x1B, 0x61, 0x01})       // center
	b.Write([]byte{0x1B, 0x45, 0x01})       // bold on
	b.WriteString("VIRTRIG XLANG RECEIPT\n")
	b.Write([]byte{0x1B, 0x45, 0x00})       // bold off
	b.Write([]byte{0x1B, 0x61, 0x00})       // left
	b.WriteString(fmt.Sprintf("Lot: %s\nStatus: VERIFIED\n", lotID))
	b.Write([]byte{0x1B, 0x61, 0x01})       // center
	b.Write([]byte{0x1D, 0x28, 0x6B, 0x03, 0x00, 0x31, 0x43, 0x05})
	b.Write([]byte{0x1D, 0x28, 0x6B, byte(qrLen & 0xFF), byte((qrLen >> 8) & 0xFF), 0x31, 0x50, 0x30})
	b.Write(qrURL)
	b.Write([]byte{0x1D, 0x28, 0x6B, 0x03, 0x00, 0x31, 0x51, 0x30})
	b.WriteString("\n\n")
	b.Write([]byte{0x1D, 0x56, 0x00})       // GS V 0 cut
	return b.Bytes()
}

func main() {
	zplPort := flag.Int("zpl-port", 0, "ZPL TCP port")
	tsplPort := flag.Int("tspl-port", 0, "TSPL TCP port")
	escPort := flag.Int("escpos-port", 0, "ESC/POS TCP port")
	lotID := flag.String("lot-id", "XLANG-2026-001", "Lot identifier")
	mode := flag.String("mode", "normal", "Mode: normal | fault-check | recover | interrupted")
	flag.Parse()

	res := Result{Language: "go", Mode: *mode, LotID: *lotID}

	switch *mode {
	case "normal":
		hi, err := tcpRoundTrip(*zplPort, []byte("~HI"), 10)
		if err != nil {
			fmt.Fprintf(os.Stderr, "ZPL ~HI error: %v\n", err)
			os.Exit(1)
		}
		res.ZplHi = strings.Trim(strings.TrimSpace(string(hi)), "\x02\x03")

		hs, err := tcpRoundTrip(*zplPort, []byte("~HS"), 60)
		if err != nil {
			fmt.Fprintf(os.Stderr, "ZPL ~HS error: %v\n", err)
			os.Exit(1)
		}
		paperOut, paused, err := parseZplHs(hs)
		if err != nil || paperOut != "0" || paused != "0" {
			fmt.Fprintf(os.Stderr, "ZPL not ready: paper=%s paused=%s err=%v\n", paperOut, paused, err)
			os.Exit(1)
		}
		res.ZplPaperOut = paperOut
		res.ZplPaused = paused

		zpl := fmt.Sprintf(
			"^XA^PW400^LL560\r\n"+
				"^FO16,16^GB368,528,2^FS\r\n"+
				"^FO28,32^A0N,24,24^FDLOT %s^FS\r\n"+
				"^FO28,110^BY2,2,80^BCN,80,Y,N,N^FD%s^FS\r\n"+
				"^FO120,250^BQN,2,5^FDQA,https://virtrig.invalid/zpl/%s^FS\r\n"+
				"^XZ\r\n",
			*lotID, *lotID, *lotID,
		)
		if _, err := tcpRoundTrip(*zplPort, []byte(zpl), 0); err != nil {
			fmt.Fprintf(os.Stderr, "ZPL send error: %v\n", err)
			os.Exit(1)
		}

		tsplSt, err := tcpRoundTrip(*tsplPort, []byte{0x1B, '!', '?'}, 1)
		if err != nil || len(tsplSt) < 1 || tsplSt[0] != 0x00 {
			fmt.Fprintf(os.Stderr, "TSPL status error: st=%v err=%v\n", tsplSt, err)
			os.Exit(1)
		}
		res.TsplStatus = int(tsplSt[0])

		tspl := fmt.Sprintf(
			"SIZE 100 mm,150 mm\r\nGAP 3 mm,0 mm\r\nDIRECTION 1,0\r\nCLS\r\n"+
				"BOX 20,20,780,1180,4\r\n"+
				"CIRCLE 640,40,96,6\r\n"+
				"ELLIPSE 40,760,220,90,6\r\n"+
				"DIAGONAL 40,880,740,940,4\r\n"+
				"TEXT 40,40,\"4\",0,1,1,\"SHIP %s\"\r\n"+
				"BARCODE 60,200,\"128\",120,1,0,3,3,\"SHIP-%s\"\r\n"+
				"QRCODE 80,440,M,6,A,0,\"https://virtrig.invalid/tspl/%s\"\r\n"+
				"DMATRIX 460,440,220,220,x6,r0,\"DM-%s\"\r\n"+
				"PRINT 1,1\r\n",
			*lotID, *lotID, *lotID, *lotID,
		)
		if _, err := tcpRoundTrip(*tsplPort, []byte(tspl), 0); err != nil {
			fmt.Fprintf(os.Stderr, "TSPL send error: %v\n", err)
			os.Exit(1)
		}

		escSt, err := tcpRoundTrip(*escPort, []byte{0x10, 0x04, 0x01}, 1)
		if err != nil || len(escSt) < 1 || (escSt[0]&0x08) != 0 {
			fmt.Fprintf(os.Stderr, "ESC/POS status error: st=%v err=%v\n", escSt, err)
			os.Exit(1)
		}
		res.EscStatus = int(escSt[0])

		if _, err := tcpRoundTrip(*escPort, buildEscPosReceipt(*lotID), 0); err != nil {
			fmt.Fprintf(os.Stderr, "ESC/POS send error: %v\n", err)
			os.Exit(1)
		}

	case "fault-check":
		hs, err := tcpRoundTrip(*zplPort, []byte("~HS"), 60)
		if err != nil {
			fmt.Fprintf(os.Stderr, "ZPL fault ~HS error: %v\n", err)
			os.Exit(1)
		}
		paperOut, paused, err := parseZplHs(hs)
		if err != nil {
			fmt.Fprintf(os.Stderr, "ZPL fault parse error: %v\n", err)
			os.Exit(1)
		}
		res.ZplPaperOut = paperOut
		res.ZplPaused = paused

		tsplSt, err := tcpRoundTrip(*tsplPort, []byte{0x1B, '!', '?'}, 1)
		if err != nil || len(tsplSt) < 1 {
			fmt.Fprintf(os.Stderr, "TSPL fault status error: %v\n", err)
			os.Exit(1)
		}
		res.TsplStatus = int(tsplSt[0])

		escPaper, err := tcpRoundTrip(*escPort, []byte{0x10, 0x04, 0x04}, 1)
		if err != nil || len(escPaper) < 1 {
			fmt.Fprintf(os.Stderr, "ESC/POS paper status error: %v\n", err)
			os.Exit(1)
		}
		res.EscPaper = int(escPaper[0])

	case "recover":
		// Resume paused ZPL (~PS) and cancel all pending jobs (~JA), then verify ~HS ready
		if _, err := tcpRoundTrip(*zplPort, []byte("~JA~PS"), 0); err != nil {
			fmt.Fprintf(os.Stderr, "ZPL ~JA~PS error: %v\n", err)
			os.Exit(1)
		}
		time.Sleep(50 * time.Millisecond)
		hs, err := tcpRoundTrip(*zplPort, []byte("~HS"), 60)
		if err != nil {
			fmt.Fprintf(os.Stderr, "ZPL post-recover ~HS error: %v\n", err)
			os.Exit(1)
		}
		paperOut, paused, err := parseZplHs(hs)
		if err != nil || paused != "0" {
			fmt.Fprintf(os.Stderr, "ZPL still paused: paper=%s paused=%s err=%v\n", paperOut, paused, err)
			os.Exit(1)
		}
		res.ZplPaperOut = paperOut
		res.ZplPaused = paused

	case "refused-check":
		_, err := tcpRoundTrip(*zplPort, []byte("~HS"), 60)
		if err == nil {
			fmt.Fprintf(os.Stderr, "Expected connection refusal while printer offline\n")
			os.Exit(1)
		}
		res.Refused = true

	case "interrupted":
		// Send truncated ZPL without ^XZ, disconnect, then send clean recovery label
		if _, err := tcpRoundTrip(*zplPort, []byte("^XA^FO10,10^A0N,20,20^FDTRUNCATED"), 0); err != nil {
			fmt.Fprintf(os.Stderr, "ZPL interrupted send error: %v\n", err)
			os.Exit(1)
		}
		time.Sleep(50 * time.Millisecond)
		rec := fmt.Sprintf("^XA^PW400^LL560^FO28,40^A0N,24,24^FDRECOVERED-%s^FS^XZ\r\n", *lotID)
		if _, err := tcpRoundTrip(*zplPort, []byte(rec), 0); err != nil {
			fmt.Fprintf(os.Stderr, "ZPL recovery send error: %v\n", err)
			os.Exit(1)
		}
	default:
		fmt.Fprintf(os.Stderr, "Unknown mode: %s\n", *mode)
		os.Exit(2)
	}

	enc, _ := json.Marshal(res)
	fmt.Println(string(enc))
}
