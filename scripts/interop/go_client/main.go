package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"net"
	"os"
	"strings"
	"time"

	"github.com/simonvetter/modbus"
)

type Endpoints struct {
	CtrlPort      int `json:"ctrl_port"`
	PlcTcpPort    int `json:"plc_tcp_port"`
	PlcRtuPort    int `json:"plc_rtu_port"`
	ScaleSicsPort int `json:"scale_sics_port"`
	SensorTcpPort int `json:"sensor_tcp_port"`
}

func ctrlCmd(port int, payload string) {
	conn, err := net.DialTimeout("tcp", fmt.Sprintf("127.0.0.1:%d", port), 2*time.Second)
	if err != nil {
		panic(err)
	}
	defer conn.Close()
	_, err = conn.Write([]byte(payload + "\n"))
	if err != nil {
		panic(err)
	}
	line, err := bufio.NewReader(conn).ReadString('\n')
	if err != nil || !strings.Contains(line, "true") {
		panic(fmt.Sprintf("ctrl failed: %q err=%v", line, err))
	}
}

func assertEq[T comparable](got, want T, label string) {
	if got != want {
		panic(fmt.Sprintf("%s: got %v, want %v", label, got, want))
	}
}

func lineExchange(port int, req string) string {
	conn, err := net.DialTimeout("tcp", fmt.Sprintf("127.0.0.1:%d", port), 2*time.Second)
	if err != nil {
		panic(err)
	}
	defer conn.Close()
	_ = conn.SetDeadline(time.Now().Add(2 * time.Second))
	_, err = conn.Write([]byte(req))
	if err != nil {
		panic(err)
	}
	line, err := bufio.NewReader(conn).ReadString('\n')
	if err != nil {
		panic(err)
	}
	return line
}

func main() {
	if len(os.Args) < 2 {
		os.Exit(2)
	}
	var ep Endpoints
	if err := json.Unmarshal([]byte(os.Args[1]), &ep); err != nil {
		panic(err)
	}

	// 1. Normal Modbus TCP + CDAB float32 + read-only 0x02 exception
	client, err := modbus.NewClient(&modbus.ClientConfiguration{
		URL:     fmt.Sprintf("tcp://127.0.0.1:%d", ep.PlcTcpPort),
		Timeout: 1500 * time.Millisecond,
	})
	if err != nil {
		panic(err)
	}
	if err := client.Open(); err != nil {
		panic(err)
	}
	_ = client.SetUnitId(1)

	hrs, err := client.ReadRegisters(0, 2, modbus.HOLDING_REGISTER)
	if err != nil {
		panic(err)
	}
	assertEq(hrs[0], uint16(1234), "hr0")
	assertEq(hrs[1], uint16(5678), "hr1")

	irs, err := client.ReadRegisters(0, 2, modbus.INPUT_REGISTER)
	if err != nil {
		panic(err)
	}
	assertEq(irs[0], uint16(4321), "ir0")
	assertEq(irs[1], uint16(8765), "ir1")

	coils, err := client.ReadCoils(0, 4)
	if err != nil {
		panic(err)
	}
	assertEq(coils[0], true, "coil0")
	assertEq(coils[1], false, "coil1")
	assertEq(coils[2], true, "coil2")

	dis, err := client.ReadDiscreteInputs(0, 4)
	if err != nil {
		panic(err)
	}
	assertEq(dis[1], true, "di1")
	assertEq(dis[3], true, "di3")

	if err := client.WriteRegister(5, 2468); err != nil {
		panic(err)
	}
	v5, err := client.ReadRegister(5, modbus.HOLDING_REGISTER)
	if err != nil {
		panic(err)
	}
	assertEq(v5, uint16(2468), "hr5")

	if err := client.WriteRegisters(6, []uint16{333, 444}); err != nil {
		panic(err)
	}
	v67, err := client.ReadRegisters(6, 2, modbus.HOLDING_REGISTER)
	if err != nil {
		panic(err)
	}
	assertEq(v67[0], uint16(333), "hr6")
	assertEq(v67[1], uint16(444), "hr7")

	// CDAB float32 (25.5)
	fw, err := client.ReadRegisters(20, 2, modbus.HOLDING_REGISTER)
	if err != nil {
		panic(err)
	}
	bits := (uint32(fw[1]) << 16) | uint32(fw[0])
	assertEq(math.Float32frombits(bits), float32(25.5), "cdab float32")

	// Read-only register 10 -> ErrIllegalDataAddress (0x02)
	roErr := client.WriteRegister(10, 99)
	if !errors.Is(roErr, modbus.ErrIllegalDataAddress) {
		panic(fmt.Sprintf("expected ErrIllegalDataAddress, got %v", roErr))
	}

	// 2. Protocol error 0x06 + recovery
	ctrlCmd(ep.CtrlPort, `{"cmd":"inject_fault","rule":{"id":"go-busy","device_id":"plc-tcp","kind":"protocol_error","protocol_error_code":6,"max_triggers":1}}`)
	_, busyErr := client.ReadRegister(0, modbus.HOLDING_REGISTER)
	if !errors.Is(busyErr, modbus.ErrServerDeviceBusy) {
		panic(fmt.Sprintf("expected ErrServerDeviceBusy, got %v", busyErr))
	}
	rec0, err := client.ReadRegister(0, modbus.HOLDING_REGISTER)
	if err != nil {
		panic(err)
	}
	assertEq(rec0, uint16(1234), "recovery after 0x06")
	_ = client.Close()

	// 3. Malformed payload + recovery
	ctrlCmd(ep.CtrlPort, `{"cmd":"inject_fault","rule":{"id":"go-bad","device_id":"plc-tcp","kind":"malformed_payload","malformed_payload_hex":"deadbeef0102","max_triggers":1}}`)
	cBad, _ := modbus.NewClient(&modbus.ClientConfiguration{URL: fmt.Sprintf("tcp://127.0.0.1:%d", ep.PlcTcpPort), Timeout: 400 * time.Millisecond})
	_ = cBad.Open()
	_ = cBad.SetUnitId(1)
	if _, err := cBad.ReadRegister(0, modbus.HOLDING_REGISTER); err == nil {
		panic("expected error on malformed payload")
	}
	_ = cBad.Close()
	ctrlCmd(ep.CtrlPort, `{"cmd":"clear_faults","device":"plc-tcp"}`)

	// 4. Timeout (drop_response) + disconnect + OS ECONNREFUSED + same-port recovery
	ctrlCmd(ep.CtrlPort, `{"cmd":"inject_fault","rule":{"id":"go-drop","device_id":"plc-tcp","kind":"drop_response","max_triggers":1}}`)
	cDrop, _ := modbus.NewClient(&modbus.ClientConfiguration{URL: fmt.Sprintf("tcp://127.0.0.1:%d", ep.PlcTcpPort), Timeout: 250 * time.Millisecond})
	_ = cDrop.Open()
	_ = cDrop.SetUnitId(1)
	if _, err := cDrop.ReadRegister(0, modbus.HOLDING_REGISTER); !errors.Is(err, modbus.ErrRequestTimedOut) {
		panic(fmt.Sprintf("expected ErrRequestTimedOut, got %v", err))
	}
	_ = cDrop.Close()

	ctrlCmd(ep.CtrlPort, `{"cmd":"inject_fault","rule":{"id":"go-disc","device_id":"plc-tcp","kind":"disconnect","max_triggers":1}}`)
	cDisc, _ := modbus.NewClient(&modbus.ClientConfiguration{URL: fmt.Sprintf("tcp://127.0.0.1:%d", ep.PlcTcpPort), Timeout: 500 * time.Millisecond})
	_ = cDisc.Open()
	_ = cDisc.SetUnitId(1)
	if _, err := cDisc.ReadRegister(0, modbus.HOLDING_REGISTER); err == nil {
		panic("expected error on abrupt disconnect")
	}
	_ = cDisc.Close()

	ctrlCmd(ep.CtrlPort, `{"cmd":"refuse","device":"plc-tcp"}`)
	cRef, _ := modbus.NewClient(&modbus.ClientConfiguration{URL: fmt.Sprintf("tcp://127.0.0.1:%d", ep.PlcTcpPort), Timeout: 500 * time.Millisecond})
	if err := cRef.Open(); err == nil {
		panic("expected ECONNREFUSED")
	}
	ctrlCmd(ep.CtrlPort, `{"cmd":"recover","device":"plc-tcp"}`)
	cRec, _ := modbus.NewClient(&modbus.ClientConfiguration{URL: fmt.Sprintf("tcp://127.0.0.1:%d", ep.PlcTcpPort), Timeout: 1500 * time.Millisecond})
	if err := cRec.Open(); err != nil {
		panic(err)
	}
	_ = cRec.SetUnitId(1)
	vRec, err := cRec.ReadRegister(0, modbus.HOLDING_REGISTER)
	if err != nil {
		panic(err)
	}
	assertEq(vRec, uint16(1234), "same-port recovery")
	_ = cRec.Close()

	// 5. Modbus RTU-over-TCP (simonvetter/modbus rtuovertcp://)
	rtuCli, err := modbus.NewClient(&modbus.ClientConfiguration{
		URL:     fmt.Sprintf("rtuovertcp://127.0.0.1:%d", ep.PlcRtuPort),
		Timeout: 1500 * time.Millisecond,
	})
	if err != nil {
		panic(err)
	}
	if err := rtuCli.Open(); err != nil {
		panic(err)
	}
	_ = rtuCli.SetUnitId(2)
	rtuRegs, err := rtuCli.ReadRegisters(0, 2, modbus.HOLDING_REGISTER)
	if err != nil {
		panic(err)
	}
	assertEq(rtuRegs[0], uint16(777), "rtu0")
	assertEq(rtuRegs[1], uint16(888), "rtu1")
	_ = rtuCli.Close()

	// 6. MT-SICS & Generic TCP over Go net.Conn
	s1 := lineExchange(ep.ScaleSicsPort, "S\r\n")
	if !strings.Contains(s1, "150.25 g") {
		panic(fmt.Sprintf("bad MT-SICS: %q", s1))
	}
	assertEq(lineExchange(ep.SensorTcpPort, "PING\r\n"), "PONG\r\n", "generic PING")
	assertEq(lineExchange(ep.SensorTcpPort, "TEMP?\r\n"), "TEMP=21.5\r\n", "generic TEMP?")

	fmt.Println("GO simonvetter/modbus PASS (6 cases: modbus_tcp+exceptions+CDAB, 0x06+recovery, malformed+recovery, timeout+disconnect+ECONNREFUSED+recovery, rtuovertcp, mt_sics+generic_tcp)")
}
