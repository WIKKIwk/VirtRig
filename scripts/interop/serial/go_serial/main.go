package main

import (
	"bufio"
	"fmt"
	"os"
	"strings"
	"time"

	"go.bug.st/serial"
)

func exchange(port serial.Port, reader *bufio.Reader, cmd string) (string, error) {
	if _, err := port.Write([]byte(cmd)); err != nil {
		return "", err
	}
	return reader.ReadString('\n')
}

func main() {
	if len(os.Args) < 3 {
		fmt.Fprintln(os.Stderr, "Usage: go-serial-interop <port_a> <port_b>")
		os.Exit(2)
	}
	portA, portB := os.Args[1], os.Args[2]

	ports, _ := serial.GetPortsList()
	autoDiscovered := false
	for _, p := range ports {
		if p == portA || p == portB {
			autoDiscovered = true
		}
	}

	mode := &serial.Mode{BaudRate: 115200}
	for cycle := 1; cycle <= 3; cycle++ {
		p, err := serial.Open(portA, mode)
		if err != nil {
			fmt.Fprintf(os.Stderr, "cycle %d open failed: %v\n", cycle, err)
			os.Exit(1)
		}
		_ = p.SetReadTimeout(2 * time.Second)
		r := bufio.NewReader(p)
		s1, err := exchange(p, r, "S\r\n")
		if err != nil || !strings.Contains(s1, "123.45 g\r\n") {
			fmt.Fprintf(os.Stderr, "cycle %d S mismatch: %q (%v)\n", cycle, s1, err)
			os.Exit(1)
		}
		t, err := exchange(p, r, "T\r\n")
		if err != nil || !strings.Contains(t, "T S") {
			fmt.Fprintf(os.Stderr, "cycle %d T mismatch: %q (%v)\n", cycle, t, err)
			os.Exit(1)
		}
		s0, err := exchange(p, r, "S\r\n")
		if err != nil || !strings.Contains(s0, "0.00 g\r\n") {
			fmt.Fprintf(os.Stderr, "cycle %d tared S mismatch: %q (%v)\n", cycle, s0, err)
			os.Exit(1)
		}
		tac, err := exchange(p, r, "TAC\r\n")
		if err != nil || tac != "TAC A\r\n" {
			fmt.Fprintf(os.Stderr, "cycle %d TAC mismatch: %q (%v)\n", cycle, tac, err)
			os.Exit(1)
		}
		s2, err := exchange(p, r, "S\r\n")
		if err != nil || !strings.Contains(s2, "123.45 g\r\n") {
			fmt.Fprintf(os.Stderr, "cycle %d restored S mismatch: %q (%v)\n", cycle, s2, err)
			os.Exit(1)
		}
		_ = p.Close()
	}

	pa, err := serial.Open(portA, mode)
	if err != nil {
		fmt.Fprintf(os.Stderr, "open portA failed: %v\n", err)
		os.Exit(1)
	}
	defer pa.Close()
	pb, err := serial.Open(portB, mode)
	if err != nil {
		fmt.Fprintf(os.Stderr, "open portB failed: %v\n", err)
		os.Exit(1)
	}
	defer pb.Close()

	ra, _ := exchange(pa, bufio.NewReader(pa), "S\r\n")
	rb, _ := exchange(pb, bufio.NewReader(pb), "S\r\n")
	if !strings.Contains(ra, "123.45 g\r\n") || !strings.Contains(rb, "77.50 g\r\n") {
		fmt.Fprintf(os.Stderr, "isolation mismatch: a=%q b=%q\n", ra, rb)
		os.Exit(1)
	}

	fmt.Printf("GO_SERIAL_OK enumerated_count=%d pty_auto_discovered=%v\n", len(ports), autoDiscovered)
}
