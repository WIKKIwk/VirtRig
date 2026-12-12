# Simulation lifecycle reliability

**Milestone 25 · 12 December 2026 UTC**

The [baseline](https://github.com/WIKKIwk/VirtRig/tree/d6b7e4ce78a947b44ac21db52a658809a6d9e424)
could report a stopped engine while a port still accepted traffic. Cancelling
the second device's startup was sufficient. On the
[qualified revision](https://github.com/WIKKIwk/VirtRig/tree/ecec326e8378f9abe74340d6fa036aae70bc258c),
the same cancellation reaches the caller after rollback. A separate socket
can immediately bind and listen on the first device's port.

The unit of rollback is **the set of resources acquired by this startup**.
A failure in C releases its partially initialized resources, then B and A in
that order. A previously running device stays up. An explicit engine stop
drains the whole session. See the [operation contract](../ARCHITECTURE.md#4-simulation-lifecycle-and-ownership)
and the [dependency review](SUPPLY_CHAIN_AUDIT.md).

## Reproduce the original failure

Run the following on each revision in a fresh development environment.
The second device waits on a barrier after the first has a real loopback
listener. No timer determines the cancellation point.

```python
import asyncio
import socket
from unittest.mock import patch

from virtrig import DeviceConfig, EngineConfig, SimulationEngine, TransportConfig


async def check():
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id=name,
                protocol="generic_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
            )
            for name in ("a", "b")
        ]
    )
    engine = SimulationEngine(cfg)
    entered = asyncio.Event()

    async def paused():
        entered.set()
        await asyncio.Event().wait()

    try:
        with patch.object(engine.devices.get("b"), "start", paused):
            task = asyncio.create_task(engine.start())
            await asyncio.wait_for(entered.wait(), 3)
            endpoint = engine.get_address("a").as_tuple()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            else:
                raise AssertionError("cancellation was lost")
            assert not engine.is_running
            with socket.socket() as probe:
                probe.bind(endpoint)
                probe.listen(1)
    finally:
        await engine.stop()


asyncio.run(check())
```

The baseline catches `Exception` during startup.
[Task cancellation](https://docs.python.org/3/library/asyncio-task.html#task-cancellation)
raises `CancelledError`, a `BaseException`. The old rollback missed that
exit and initial lifecycle faults ran outside its scope. A separate baseline
probe also completed a TCP connect to the supposedly stopped device before
the explicit stop in `finally`.

## Findings and acceptance tests

Severity reflects the observed impact on a local test session. Each row gives
the trigger, the previous behavior, the owner responsible for release and the
result required by the regression. The first two tables cover the clean
baseline and the independent Milestone 24 reproductions. Later fault injection
also tested failure paths in intermediate Milestone 25 revisions.

### Resource ownership

| Impact and trigger | Failure and cause | Verified outcome |
| --- | --- | --- |
| High · Cancel the second start, or interrupt the current transport after allocation | The lifecycle manager skipped cancellation. A device could have a listener before its running flag was set. | The device records ownership before awaiting each acquisition. The current and earlier new listeners close. Immediate rebind and retry succeed. |
| High · Raise while applying initial faults after two binds | Both listeners survived and `is_running` stayed true. Initial faults ran after the startup transaction. | Fault setup is part of the transaction. Both probes fail to connect and the flag is false. A three-device failure runs release hooks in C, B, A order. |
| High · Occupy the first, second or third port with an unrelated listener | Blanket rollback could stop a device that was already running. Registration could also drop an active owner. | The owner list contains only new devices. The foreign socket still accepts a connection and the previous device keeps its address. An active device cannot be unregistered. |
| High · Interrupt a PTY after link creation or stop after replacing its path | A pre-existing dangling link could disappear. A path alone was insufficient proof of ownership. | Refuse occupied paths. Check link identity and target before removal. Close both owned descriptors and preserve a replacement link and the caller's PTY pair. |
| High · Interrupt a serial or SocketCAN session before its worker starts | The handle could exist without a running session task. | Close the acquired descriptor or handle even if handler execution never began. Verify by `fstat`, Windows exclusive file reopening and the independent Linux virtual bus test below. |
| High · Cancel recorder subscription after opening the trace | The failed subscription left an open file. A second close could also return while a detached recorder was still draining. | The recorder closes on subscription failure. Direct event close and engine stop wait for the same drain. Cancellation still reaches the waiter. |
| High · Interrupt IPP startup after spawning the provider | The child and private spool survived the failure. Failed worker creation could strand resources. | The printer terminates and waits for its own child, joins ingestion and removes its private spool. A foreign listener remains usable. Inspector startup failure and incomplete HTTP clients also release their sockets. |
| Medium · Reuse a printer ID or discard stopped sessions | A global lookup returned the wrong session. Three of three stopped stores remained addressable. | Only one active owner resolves. Overlap returns `None`, removing one owner restores the other and no stopped owner resolves. An explicitly saved store stays readable. |
| Medium · Charge 1,048,577 bytes to a 1,048,576-byte history | The store exempted its final entry from eviction. | Reject the over-budget entry, increment `rejected_count` and preserve an existing in-budget job. The empty-store probe retains zero bytes. |

The executable cases are in [simulation lifecycle](../../tests/test_simulation_lifecycle.py),
[serial transport](../../tests/test_serial_port_transport.py) and
[printing lifecycle](../../tests/test_printing_lifecycle.py). The Windows test
uses an exclusive temporary file handle. POSIX serial I/O uses a private PTY.
No physical serial, CAN or printing device was used.

### Other confirmed baseline defects

| Impact and reproduction | Cause and regression criterion |
| --- | --- |
| High · Import a two-byte `[]` tshark file onto itself | Opening the destination truncated the source to zero bytes. Reject identical paths, hard links and symlink aliases. Stage output beside the destination and replace it only after success. The original two bytes and previous output survive failed imports. |
| High · Parse twelve `^GB10,10,1^FS` fields with an element limit of ten | Some graphic paths bypassed the counter. The parser now retains ten and emits `ELEMENT_LIMIT_EXCEEDED`. The next page gets its own budget. |
| High · Draw `^GB120,120,2^FS` on an 80 × 80 page with a 10,000-pixel cap | The final canvas passed while an intermediate 120 × 120 bitmap was allocated. The allocation probe now sees only 80 × 80 and `RASTER_TOO_LARGE`. Barcode, bitmap, text and cumulative page boundaries have independent checks. |
| High · Send `1d763000040001001d5600801d5600` over TCP | The cut scanner treated `GS V` inside a length-delimited `GS v 0` raster as a real cut. One parser receipt became two jobs and the first reported `MALFORMED_RASTER_IMAGE`. The session scanner now skips supported binary payloads. Every split yields one intact receipt and one real cut. |
| Medium · Encode `QC-24` as a standard QR | Automatic symbol selection emitted Micro QR. The helper now requests a regular QR and preserves a four-module clear border. Independent ZXing decoding returns `QRCode` and the original text. See [Segno](https://segno.readthedocs.io/en/stable/make.html) and the [QR margin guidance](https://www.qrcode.com/en/howto/code.html). |
| Medium · Compare five named printing test files with full discovery | The old list collected 89 cases on the combined audit tree and omitted the proposed TSPL and external renderer modules. CI now discovers the complete test tree with both extras. The external .NET helper remains outside main. |
| Medium · Query the installed pytest 8.4.2 and its lock constraints | Two advisory records mapped to one affected test dependency. The revised lock and separate test environments are covered in the [supply-chain audit](SUPPLY_CHAIN_AUDIT.md). |
| Low · Compare the security policy with published metadata | The previous table called 0.3.x the current release candidate. [SECURITY.md](../../SECURITY.md) now separates release channels from decisions about backports. |

See [printer boundaries](../../tests/test_printing_bounds.py) and
[recording and replay](../../tests/test_recording_and_replay.py). These checks
cover existing commands. They do not qualify the proposed media, renderer or
TSPL implementations in PRs #33–#35.

### Interruptions found during qualification

| Probe | Observation before the correction | Acceptance after the correction |
| --- | --- | --- |
| Cancel from `engine.started` just before the caller receives its result | A new session could escape its cancelled owner, or rollback could stop a pre-existing listener. | The initiating caller rolls back the handoff and excludes earlier owners. Repeating start after late registration acquires just the missing device. |
| Queue cancellation at the startup handoff using `call_soon` with three other callers | In 25 of 25 trials the initiating caller rolled back but all three joiners received a stale address. They waited for the allocation task alone. | All four callers now observe cancellation after rollback in 25 of 25 trials. On success each caller gets an independent address mapping. A protocol failure surfaces after recorder cleanup. |
| Stop a synchronous harness inside a caller's handled exception | The worker error was attached to the unrelated exception and stop appeared to succeed. | Only an exception from this cleanup scope can take precedence. The independent worker failure propagates. |
| Fail removal of the first CLI signal handler | The second removal and logger unsubscribe were skipped. | Unwind all registered cleanup callbacks. The removal failure propagates on a normal exit. A scenario failure keeps its original traceback and the cleanup note. |
| Fail an interop client's launch or cancel it while connected | One of five listeners stayed open. On cancellation the child also survived. | The runner drains the control channel and waits for its child. All five sockets can be rebound immediately in the independent probe. |
| Interrupt the original virtual CAN check with a sender failure | The capture process kept waiting for frames after its caller exited. | Wait for the post-bind log, terminate and reap the capture on failure and discard its temporary log. |
| Reopen the first listener while the last subscriber is finalizing | In [88c5e52](https://github.com/WIKKIwk/VirtRig/tree/88c5e525a44e115f2c9f0ec2729ea6e9eac42c98) the manager released its lock before event cleanup. Both an outside caller and the callback could start a device through the manager, the entire registry or a direct device reference. In all six cases the port accepted TCP after a successful stop. | Device control remains reserved through the last callback. All six requests raise `RuntimeError`, all six ports stay closed and an explicit start after shutdown succeeds. The same rule protects failed-start cleanup. |
| Stop A in B's startup hook or reuse the scenario runner during finalization | The protocol hook inherited the controller's task identity. Startup returned an invalid address for A. A previously obtained scenario runner could also start work while events were closing. | A shared callback check forbids cross-device control. The transaction rolls back both devices. The scenario runner checks session stability on entry. |
| Call lifecycle control recursively from a protocol hook | Waiting on the transaction's own lock timed out. | The callback gets `RuntimeError`. A subsequent clean start succeeds. A cancelled joining start leaves the initiating transaction running. |
| Reject task creation during a failed start and reuse the same exception object | Cleanup could leave a recorder open. Appending notes while iterating the same list could stall error reporting. | Close unscheduled coroutines, attempt cleanup inline, preserve the original error and snapshot only distinct secondary notes. |
| Interrupt synchronous worker launch after thread creation | A background worker could remain after an unsuccessful start. | The startup handoff waits for loop readiness, handles early failure and joins an already-started worker. Reuse succeeds. |
| Interrupt event close while a subscriber finalizes, then stop the engine concurrently | An open file could outlive either close path. | Close waits for the shared drain, except for a subscriber already inside it. The unsubscribe, flush and close callbacks run even when the direct caller is cancelled. |
| Raise in both connection setup and disconnect, or fail a stream producer | Disconnect replaced the first exception and a completed stream error could go unread. | Retrieve finished and interrupted task results. Report secondary failures with the primary traceback. Aggregate independent cleanup failures. |
| Stop the engine while an adapter is finalizing a peer EOF | On [56e7aac](https://github.com/WIKKIwk/VirtRig/tree/56e7aac8288d5683c440f64ef9139e592c773a6a), transport cancellation interrupted the in-progress disconnect hook. All 50 test files stayed open until the independent probe cleaned them up. | The handler now joins the disconnect hook even when EOF arrives before shutdown. All 50 files closed and all 50 ports could be rebound. The 25 injected release errors reached the caller. The other 25 stops returned normally. |
| Fail the first of two writer closes | The second writer remained open. | Attempt every close, collect handler results and wait for the listener. A single-session transport reports both a close and a handler failure. |
| Discard 100 short-lived printer engines with cyclic GC paused | 100 engines, 100 stores and 100 locks survived until collection. Windows process handles rose by one across the workload. | The scenario runner and TCP accept callback no longer keep idle owners in reference cycles. The same CPython probe retained 0 of each before collection. |
| Occupy the TCP port used by the CLI recording test | A literal replacement missed the actual port in the example. Two otherwise independent runs collided. | Set the parsed test port to zero. Parallel core and candidate wheel runs now select ephemeral ports. |
| Raise during all seven Modbus client connects in the soak harness | Seven failed starts, no client closes, zero reported errors and exit 0. The old harness ignored exceptions returned by `gather`. | Seven closes, seven reported errors, a persisted failed report and exit 1. Every successful run accounts for all eleven workers. Idle workers and operation errors are reported separately. |

### What the tests control

The [lifecycle tests](../../tests/test_simulation_lifecycle.py) inject failures
before allocation, after bind, at synchronous registration, in protocol setup,
in the second device, during initial faults, at worker launch and at the return
from startup. Barriers determine ordering. Timeouts serve as deadlock guards.
They also exercise four callers, stop during start, repeated cancellation,
repeated stop, context-body errors, active TCP streams, pending subscribers,
scenario triggers and virtual-clock waiters.

A successful stop attempts all releases and waits for owned work. If an
individual release fails, the caller receives the failure and can retry stop.
Tests deliberately fail multiple release hooks and retain the original
exception when unwinding a context. A callback that never cooperates with
cancellation can still prevent completion.

## Measured lifecycle stress

[The stress script](../../scripts/lifecycle_stress.py) runs one warm-up per
phase before sampling. Every normal cycle opens a real ephemeral port, stops
and immediately rebinds. The cancellation and failure phases interrupt C after
two listener allocations. The four-caller phase runs four starts followed by
four stops. The active-client phase checks a round trip, EOF, recorder content,
file closure and subscriber finalization. The mixed phase includes TCP and a
virtual ZPL printer. POSIX adds a private PTY link and serial I/O over a second
test pair. The worker phase enters and exits the synchronous harness.

| Phase | Cycles per CI host | Local extended cycles | Extended time (s) |
| --- | ---: | ---: | ---: |
| Start, stop, rebind | 1,000 | 30,000 | 11.9548 |
| Cancel third startup | 100 | 500 | 0.3730 |
| Fail third startup | 100 | 500 | 0.3572 |
| Concurrent lifecycle calls | 100 | 500 | 0.2819 |
| Client, recorder and subscriber | 100 | 500 | 0.6729 |
| Mixed transports | 100 | 500 | 4.5655 |
| Synchronous worker | 100 | 500 | 0.3917 |
| **Measured total** | **1,600** | **33,000** | **18.5970** |

Elapsed values sum measured phase times. Seven warm-ups per invocation and
setup are excluded. RSS is a resident memory sample in MiB. Counts are from
the same process before and after the measured phases on Python 3.12.13.

| Host and evidence | Cycles | Time (s) | RSS before → after | FD or handle count | Tasks / Python threads / children |
| --- | ---: | ---: | --- | --- | --- |
| [Linux](https://github.com/WIKKIwk/VirtRig/actions/runs/49026603010/job/150800495854) | 1,600 | 0.6824 | 55.035 → 57.676 | 11 → 11 FDs | 1 / 1 / 0 at both ends |
| [macOS](https://github.com/WIKKIwk/VirtRig/actions/runs/49026603010/job/150800495671) | 1,600 | 3.7030 | 54.797 → 57.281 | 11 → 11 FDs | 1 / 1 / 0 at both ends |
| [Windows](https://github.com/WIKKIwk/VirtRig/actions/runs/49026603010/job/150800495873) | 1,600 | 3.3140 | 50.188 → 53.211 | 231 → 231 handles | 1 / 1 / 0 at both ends |
| macOS arm64, installed wheel | 1,600 | 1.7465 | 58.875 → 60.641 | 7 → 7 FDs | 1 / 1 / 0 at both ends |
| macOS arm64, installed wheel | 33,000 | 18.5970 | 50.000 → 57.859 | 7 → 7 FDs | 1 / 1 / 0 at both ends |

All sampled phase deltas other than RSS were zero in these five runs. Each
ended with zero listeners and zero scratch entries. The Windows loop maintained
two established endpoints. The check matches both endpoint tuples to the
[CPython proactor wake-up pair](https://github.com/python/cpython/blob/3.12/Lib/asyncio/proactor_events.py)
and verifies zero established endpoints after loop close. Windows had five
native threads at both measurements. Each POSIX sample had one. A separate
unrelated open file remained readable.

RSS increased during the tests. In the 30,000-cycle normal phase, the script
sampled RSS every 1,000 cycles. Every sample from cycle 3,000 through cycle
30,000 was 55,803,904 bytes. The event history
reached its 10,000-entry bound. Later phases exercised additional allocations.
A flat sample interval and matching resource counts are finite observations.
They do not establish the absence of every leak.

### Cold interpreter and repeated event loops

The [runner control](../../scripts/runner_resource_check.py) takes raw process
counts in a fresh interpreter. Two controls open and close an event loop
without any simulated endpoint. The first reads the platform string and
then the benchmark hardware metadata. After the independent process observer
starts, five pairs of workloads each run a 50-client ramp followed by a
one-second, eleven-worker soak with JSON output. Each invocation has its
own event loop. The control checks for surviving TCP sockets, Python workers,
children, output files and net counter growth across the four warm repeats.

| Runner | Cold | First loop opens | After `platform.platform()` | First and second loop closed | Before first pair | After each pair |
| --- | ---: | ---: | ---: | --- | ---: | --- |
| [Linux](https://github.com/WIKKIwk/VirtRig/actions/runs/49024330854/job/150793169073) | 7 | 10 | 10 | 7, 7 | 7 | 7, 7, 7, 7, 7 |
| [macOS](https://github.com/WIKKIwk/VirtRig/actions/runs/49024330854/job/150793169118) | 8 | 11 | 11 | 8, 8 | 8 | 8, 8, 8, 8, 8 |
| [Windows](https://github.com/WIKKIwk/VirtRig/actions/runs/49024330854/job/150793169172) | 184 | 190 | 222 | 219, 219 | 250 | 251, 251, 251, 251, 251 |

Windows showed an increase before any simulation started. The first platform
query alone increased the count by 32. Importing and using the observer also
changes the baseline. The five repeated paired measurements do not show
progressive growth. A separate macOS negative control caught an intentionally
retained listener and four additional open files after the warm-up. All test
resources were explicitly released. Cold-to-final differences remain visible
in the hour-long results below. These measurements cannot identify every
individual kernel object. The [qualified revision](https://github.com/WIKKIwk/VirtRig/actions/runs/49026603010)
reproduced all three rows, including 251 Windows handles after each pair.

## Sustained operation and connection bursts

The ramp holds real Modbus TCP, MT-SICS and generic TCP clients at a common
barrier before sending five exchanges per connected client. On this macOS
host a burst of 500 simultaneous handshakes was unreliable. One trial saw
43 connection failures. A second saw 14 and completed 2,430 of 2,500 exchanges. The
[previous wheel](https://github.com/WIKKIwk/VirtRig/tree/88c5e525a44e115f2c9f0ec2729ea6e9eac42c98)
saw 30 failed connections and completed 2,350 exchanges. It reported exit 1 with zero FD growth.
A separate three-listener `asyncio` control without VirtRig also reset 105, 81 and 42 connections in three trials at the default
backlog. The local kernel reported `kern.ipc.somaxconn=128`. Alternating
the requested backlog between 512 and 100 in six further trials produced
one run with 51 connection failures even at 512, followed by five successful runs. The
evidence is consistent with listen queue pressure. No system setting was changed.

An explicit `--connect-window 50` limits handshakes in flight. All clients
remain connected for the common traffic phase. The 50, 100, 250 and 500
client levels then completed 250, 500, 1,250 and 2,500 exchanges respectively
with zero errors. At 500 clients the FD sample at the barrier was 1,010.
After the loop closed, the process had its original four FDs and one Python
thread. The default remains an unrestricted connection burst.

On `56e7aac` both the unrestricted and staged four-level runs passed once.
To check whether the first result was repeatable, a separate probe alternated
the order of ten pairs of 500-client trials. Nine unrestricted bursts passed.
The first burst had 60 failed connections and completed 2,200 exchanges, giving
24,700 / 25,000 overall. The ten windowed trials completed 25,000 / 25,000.
No connections were retried. Each of the twenty trials ended with four FDs
and one Python thread.

On the final `ecec326` wheel the 500-client level of the unrestricted ramp
reported 36 connection failures and 2,320 / 2,500 exchanges. The process
exited with status 1.
The staged ramp passed all four levels. Repeating the six backlog trials
produced 53 connection failures in one trial at 512 and none in the other
five. In a fresh series of ten paired trials, the first unrestricted burst
had 42 failed handshakes. The captured examples were connection resets. The
other nine passed, for a total of 24,790 / 25,000 exchanges.
All ten staged trials passed, for 25,000 / 25,000. The process returned to
four FDs and one Python thread after every trial. A staged success demonstrates
concurrent traffic capacity. It does not guarantee a simultaneous connection burst.

### macOS listen queues

An independent probe read `soi_qlen`, `soi_incqlen` and `soi_qlimit` using
`proc_pidfdinfo` on its own three IPv4 loopback listeners. It measured the
queue just before the first `accept` on each listener. In a separate raw
socket control, it deferred accepting until the end of each batch and
applied a 250 ms timeout to each serial connect. Both tests distributed
500 clients across the three ports.

| Requested backlog | Actual limit per listener | Handshakes per batch | VirtRig queue lengths at first accept | Raw socket control accepted / timed out |
| ---: | ---: | ---: | --- | --- |
| 100 | 100 | 500 | 100, 100, 100 | 300 / 200 |
| 512 | 128 | 500 | 128, 128, 128 | 384 / 116 |
| 100 | 100 | 50 | 17, 17, 16 | 500 / 0 |
| 512 | 128 | 50 | 17, 17, 16 | 500 / 0 |

All four instrumented VirtRig trials completed 2,500 exchanges each. A
second pass recording all connection errors also completed all four trials.
Each test returned to its original three FDs. The measurements establish
the effective backlog cap and show that a full queue can drain successfully.
The raw control deliberately withheld acceptance. Its timeouts do not
establish the cause of each reset in the separate unrestricted bursts.

### Sustained workload

The [corrected soak](../../scripts/soak_benchmark.py) counts four Modbus TCP
workers, three RTU-over-TCP workers, three scale workers and one connection
churn worker. It records per-worker operation counts, idle workers, unexpected
errors, fault cycles, latency, heap, RSS and cleanup inside and outside the
event loop. The first 20 errors are sampled. The total is counted separately.
The recorder deliberately stops writing at 50,000 records or 20 MiB.
Subsequent dropped recording events are distinct from failed client operations.

### One-hour measurements

The [traced run](https://github.com/WIKKIwk/VirtRig/actions/runs/49017782330),
[first untraced run](https://github.com/WIKKIwk/VirtRig/actions/runs/49020158975),
[second untraced run](https://github.com/WIKKIwk/VirtRig/actions/runs/49023732953)
and [untraced run on the qualified revision](https://github.com/WIKKIwk/VirtRig/actions/runs/49026611186)
each ran on Linux and Windows. Separate macOS arm64 processes exercised
the same four revisions. **All twelve one-hour runs** recorded 60 samples, progress
from all eleven workers, zero unexpected errors and zero lingering tasks.
Across the three runs on `ecec326`, the workers completed 22,675,774
operations and 42,794 fault cycles. The eight associated hosted stress
runs also passed the unrestricted 50, 100, 250 and 500-client ramp. Each completed 4,500 exchanges with zero FD or handle
growth across each level.

| Revision and host | Tracing | Time (s) | Operations | In drain | Fault cycles | CPU (%) | p99 (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [`4cbf2cd` · Linux](https://github.com/WIKKIwk/VirtRig/actions/runs/49017782330) | on | 3,600.17 | 3,084,305 | 14 | 14,035 | 44.9 | 6.4385 |
| [`4cbf2cd` · Windows](https://github.com/WIKKIwk/VirtRig/actions/runs/49017782330) | on | 3,600.11 | 9,964,656 | 20 | 14,386 | 99.5 | 6.5170 |
| `4cbf2cd` · macOS | on | 3,600.15 | 3,112,768 | 14 | 14,064 | 35.1 | 5.7600 |
| [`fb4be30` · Linux](https://github.com/WIKKIwk/VirtRig/actions/runs/49020158975) | off | 3,600.21 | 3,817,224 | 14 | 14,277 | 13.2 | 1.3795 |
| [`fb4be30` · Windows](https://github.com/WIKKIwk/VirtRig/actions/runs/49020158975) | off | 3,600.13 | 35,888,132 | 18 | 14,382 | 99.5 | 1.7955 |
| `fb4be30` · macOS | off | 3,600.21 | 3,595,665 | 14 | 14,225 | 16.1 | 2.1640 |
| [`56e7aac` · Linux](https://github.com/WIKKIwk/VirtRig/actions/runs/49023732953) | off | 3,600.16 | 3,701,618 | 8 | 14,255 | 16.2 | 1.6715 |
| [`56e7aac` · Windows](https://github.com/WIKKIwk/VirtRig/actions/runs/49023732953) | off | 3,600.12 | 21,536,026 | 14 | 14,386 | 99.2 | 3.2050 |
| `56e7aac` · macOS | off | 3,600.05 | 3,488,021 | 14 | 14,189 | 21.9 | 3.8205 |
| [`ecec326` · Linux](https://github.com/WIKKIwk/VirtRig/actions/runs/49026611186) | off | 3,600.13 | 3,813,002 | 14 | 14,276 | 13.4 | 1.4030 |
| [`ecec326` · Windows](https://github.com/WIKKIwk/VirtRig/actions/runs/49026611186) | off | 3,600.11 | 15,667,848 | 14 | 14,390 | 99.2 | 4.2510 |
| `ecec326` · macOS | off | 3,600.26 | 3,194,924 | 14 | 14,128 | 29.8 | 4.7585 |

A Modbus TCP write/read pair counts as two operations and one latency
observation. Each RTU or scale request counts as one operation. Every churn
cycle completed one clean exchange, an abrupt disconnect and a bad CRC
injection. The successful exchange contributes one operation. Worker totals
sum to the final count. The drain column is the subset that completed after
the last sample. CPU is process time divided by elapsed time. The latency
column is the median of the 60 window p99 values. It excludes the churn worker.

RSS values are KiB. The second RSS column gives the minimum and maximum of
the last ten one-minute samples. The inner counts bracket the workload inside
one event loop. The last column includes loop startup and shutdown, platform
discovery and reporting. Windows reports process handles. Linux and macOS
report file descriptors.

| Revision and host | RSS, minute 1 → 60 | RSS, final 10 min range | FDs or handles, before → after workload | Before → after event loop |
| --- | --- | --- | --- | --- |
| [`4cbf2cd` · Linux](https://github.com/WIKKIwk/VirtRig/actions/runs/49017782330) | 66,756 → 228,908 | 209,120–228,908 | 10 → 10 | 7 → 7 |
| [`4cbf2cd` · Windows](https://github.com/WIKKIwk/VirtRig/actions/runs/49017782330) | 82,132 → 65,388 | 64,204–65,472 | 227 → 226 | 189 → 216 |
| `4cbf2cd` · macOS | 56,640 → 43,248 | 41,696–44,000 | 7 → 7 | 4 → 4 |
| [`fb4be30` · Linux](https://github.com/WIKKIwk/VirtRig/actions/runs/49020158975) | 58,240 → 60,832 | 60,604–61,152 | 10 → 10 | 7 → 7 |
| [`fb4be30` · Windows](https://github.com/WIKKIwk/VirtRig/actions/runs/49020158975) | 74,540 → 53,248 | 53,248–54,108 | 227 → 226 | 189 → 216 |
| `fb4be30` · macOS | 28,512 → 31,968 | 31,888–32,048 | 7 → 7 | 4 → 4 |
| [`56e7aac` · Linux](https://github.com/WIKKIwk/VirtRig/actions/runs/49023732953) | 58,188 → 61,280 | 60,736–61,480 | 10 → 10 | 7 → 7 |
| [`56e7aac` · Windows](https://github.com/WIKKIwk/VirtRig/actions/runs/49023732953) | 67,132 → 40,724 | 39,932–42,728 | 227 → 226 | 189 → 216 |
| `56e7aac` · macOS | 34,832 → 32,544 | 30,192–33,712 | 7 → 7 | 4 → 4 |
| [`ecec326` · Linux](https://github.com/WIKKIwk/VirtRig/actions/runs/49026611186) | 57,504 → 60,460 | 59,524–60,460 | 10 → 10 | 7 → 7 |
| [`ecec326` · Windows](https://github.com/WIKKIwk/VirtRig/actions/runs/49026611186) | 64,520 → 35,156 | 35,068–36,736 | 227 → 226 | 189 → 216 |
| `ecec326` · macOS | 54,528 → 56,736 | 56,736–56,736 | 7 → 7 | 4 → 4 |

With `tracemalloc` enabled on Linux, RSS rose from 66,756 to 228,908 KiB.
The traced Python heap went from 8,615.0 to 8,833.8 KiB over the same
interval. With tracing off, three Linux runs recorded 58,240 → 60,832,
58,188 → 61,280 and 57,504 → 60,460 KiB respectively. The measurements
span different revisions and runner instances, so they cannot isolate the allocator responsible for the
difference. The cold Windows counts also include the effects measured by
the empty-loop controls above.

Each run reached the 50,000-record limit. The benchmark offloaded JSON writes
to a worker thread. Each process reported two Python threads before closing
the event loop and one after shutdown. A separate macOS parent sampled each child
at 15-second intervals, collecting 239 observations per run.
It found at most one open trace, a maximum observed trace size of 18,505,156
bytes and no child processes of the benchmark. All four temporary directories
were empty after the workers exited. Local runs overlapped with other tests,
so these measurements are unsuitable for ranking platform performance.

### Allocation tracing on the same revision

The [15-minute control](https://github.com/WIKKIwk/VirtRig/actions/runs/49030133869) enabled `tracemalloc`
on `ecec326`. We compared it with the first 15 samples from the
[one-hour run](https://github.com/WIKKIwk/VirtRig/actions/runs/49026611186) on the same commit.
Both used Python 3.12.13 and a 60-second sampling interval. Each platform used a separate runner for each mode. The table shows samples 1 and 15. The operation counts
exclude work completed after sample 15.

| Host | `tracemalloc` | RSS (KiB) | Traced Python heap (KiB) | Operations through sample 15 |
| --- | --- | --- | --- | ---: |
| Linux | on | 68,228 → 122,320 | 8,828.3 → 8,956.0 | 825,717 |
| Linux | off | 57,504 → 60,324 | — | 952,992 |
| Windows | on | 75,676 → 52,820 | 10,493.1 → 10,994.9 | 1,451,610 |
| Windows | off | 64,520 → 35,764 | — | 3,875,278 |

On Linux, RSS rose by 54,092 KiB with tracing enabled. The traced Python
heap grew by 127.7 KiB. Without tracing, RSS rose by 2,820 KiB over the
same interval. The control reproduced the larger RSS rise with tracing
on the same code. The Linux jobs used different processors, an AMD EPYC 9V74 for the traced
run and an Intel Xeon Platinum 8573C for the untraced run. The Windows
jobs also used different CPU families. These measurements do not identify
which allocator retained the memory.

Both short runs completed with all eleven workers active, zero unexpected
errors and no leftover tasks. Their final totals, including work during
shutdown, were 825,731 operations on Linux and 1,451,624 on Windows.
The short controls are separate from the twelve one-hour runs above.

### macOS socket observations

The first macOS attempt on `ecec326` completed 3,364,479 operations and
14,153 fault cycles. The independent parent stopped recording after
147 observations. It checked local IPs before saving a sample, so the
failing address is unknown and the final parent check is missing. The
one-hour tables use a fully observed repeat. They exclude this attempt.

A separate control paused a real benchmark client immediately before
and after its first connect. On the same descriptor, psutil 7.2.2 reported
`0.0.0.0:0` in state `CLOSE` with no peer, then an established connection
with both endpoints on `127.0.0.1`. This reproduced a false positive in
the original observer. It cannot reconstruct the missing sample.

The revised parent checks local and remote addresses and records every
non-loopback tuple. An unbound socket must have an unspecified IP, port
zero, state `CLOSE` and no peer. The observer rejected all 16 synthetic
counterexamples, including wildcard listeners and non-loopback peers.
A separate 60-second control collected 34,217 samples, all loopback.
The restricted one-hour repeat recorded 5,739 loopback and
0 unbound socket observations, no unexpected endpoints and a
successful child exit. These counts include repeated samples of the same
sockets.

## Printing stress

The installed macOS arm64 wheel used real loopback TCP and the local
`ippeveprinter` provider. No system printer queue was created on this host.

| Workload | Jobs | Elapsed (s) | p95 (ms) | Retained / evicted | FD delta |
| --- | ---: | ---: | ---: | ---: | ---: |
| ZPL | 1,000 | 4.618 | 5.089 | 50 / 950 | 0 |
| ESC/POS | 1,000 | 5.494 | 6.202 | 50 / 950 | 0 |
| IPP, two pages per job | 100 | 36.067 | 396.915 | 20 / 80 | 0 |

The mixed test processed 25 jobs on each of two ZPL devices, 25 ESC/POS jobs
and five IPP jobs. Ten thermal start/stop cycles and five IPP recovery cycles
ended with zero FD growth. The probe found zero leftover spool PDFs and zero
orphan provider processes.

## Cross-platform, package and application checks

[CI run 49026603010](https://github.com/WIKKIwk/VirtRig/actions/runs/49026603010)
completed **16/16** jobs. Counts are passed / skipped for each invocation.
They must not be added across Python versions or repeated test selections.

| Runner | Core, each of Python 3.11, 3.12 and 3.13 | Printing + IPP, Python 3.12 | Additional native invocation |
| --- | ---: | ---: | --- |
| Linux | 241 / 41 | 312 / 5 | 7 / 0 with disposable CUPS and Avahi |
| macOS | 242 / 40 | 312 / 5 | 6 / 1 with disposable CUPS |
| Windows | 231 / 51 | 296 / 21 | Native file-handle probe in the suite |

On macOS the clean main wheel yielded 242 / 40 core, 312 / 5 with both
extras and 100 / 1 for the focused lifecycle, interop, boundary, serial and audit tests.
Both a direct wheel and a wheel rebuilt from the sdist installed in clean
environments with the seven core dependencies. They matched byte for byte.
The independent package check verified all 66 hashed wheel entries and
compared 61 package source files with their Git blobs. The source archive
for the measured revision contained 397 verified files and the generated
`PKG-INFO`. Wheel and sdist metadata agreed on all nine requirements, of
which three are mandatory.
Profile validation, plugin discovery, `uv pip check`, Ruff, CI Mypy and
extended Mypy passed. Isolated checks covered the application clients,
PySerial and the Python 3.14 Home Assistant helper.

**Development wheel SHA-256**

`831e43928c082678ac97470c1b840bdaff23664b24d3777d0b207ceee382273c`

This development wheel retains version metadata `0.7.0rc2`. The published
[release candidate](https://pypi.org/project/virtrig/0.7.0rc2/) is a different
artifact. The local wheel digest matched all three independent Linux builds
in the [checkout run](https://github.com/WIKKIwk/VirtRig/actions/runs/49026617999).
A separate [published stable run](https://github.com/WIKKIwk/VirtRig/actions/runs/49016027782)
used `0.6.0`. Times are per-suite elapsed seconds, excluding provisioning.

| Client | Scope | Stable Linux, 1/1 | Checkout Linux, 3/3 median | Checkout macOS, 3/3 median |
| --- | --- | ---: | ---: | ---: |
| Node-RED 5.0.10 | Full runtime, Modbus TCP and MT-SICS over PTY | 7.58 | 6.83 | 7.32 |
| Home Assistant Core 2026.12.1 | Headless Core and Modbus component, no frontend or full appliance | 19.60 | 15.90 | 18.61 |
| FUXA v1.3.6-3098 | Full server, Modbus TCP and RTU over PTY | 22.00 | 21.51 | 21.74 |

## External client lifecycle

The [independent Linux clients](https://github.com/WIKKIwk/VirtRig/actions/runs/49026614792)
exercised four TCP clients and seven languages over serial PTYs. The C11
test used one PTY and three reconnect cycles. Python, Rust, Go, Node.js,
C# and Java each completed two serial cycles, with seven FDs before and after each invocation.
The Linux SocketCAN tests actually ran. The capture showed `100#11223344`
and `101#44332211`. A separate python-can client opened and closed the bus.

The [runner regressions](../../tests/test_interop_lifecycle.py) exercise a
failed client launch, cancellation with an active control connection and a
failed sender while a capture is running. These use owned Python test
processes. The Linux job above verifies the normal path with real clients.

## Independent CAN integration

[PR #26](https://github.com/WIKKIwk/VirtRig/pull/26) remains separate from
this revision. The [reviewed head](https://github.com/WIKKIwk/VirtRig/actions/runs/48950566293)
passed 16/16 CI jobs. On the [exact candidate](https://github.com/WIKKIwk/VirtRig/actions/runs/49009331021/job/150744400223)
and on the [unmerged integration tree](https://github.com/WIKKIwk/VirtRig/actions/runs/49026621035/job/150800555868),
`cansend` and `candump -l` produced four Classical CAN and CAN FD frames in a
disposable Linux namespace. The bounded importer built two request/reply
pairs. The latest integration capture produced 1,388 bytes of JSONL.
A separate raw client compared the complete 16-byte and 72-byte Linux
frames including flags and payloads. The integration run cancelled startup
25 times after bind, closed all 25 sockets and replayed successfully. It ended
with four FDs, one thread, zero children and zero temporary files. The runner
removed the namespace.

The integration tree was `4442aa46736804a060c8ac133e35c37844b3b0ba`.
Local integration with the same candidate yielded 266 / 40 core and 336 / 5
with extras, including 32 passing recording tests. Numeric IDs determine
direction, so equal standard and extended IDs cannot have opposite roles.
The extended flag remains in the wire frame. Pairing assumes one outstanding
request per interface. A trailing request can be recorded without a replay
pair. Interface names do not participate in the final `exact_hex` lookup.
Redaction can also collapse distinct requests. Separate traces when the
interface or the masked bytes determine the reply. The default global cursor
returned `11, 22, 22` for a deliberately colliding two-response fixture.
The [documented subset](https://github.com/WIKKIwk/VirtRig/blob/c237b9d9e621c541b392d831cf3319626f85d53a/docs/TRAFFIC_RECORDING_AND_REPLAY.md)
satisfies [issue #16](https://github.com/WIKKIwk/VirtRig/issues/16). The
[author's clarification](https://github.com/WIKKIwk/VirtRig/pull/26#issuecomment-7657482149)
about interface keys is a useful documentation follow-up. The test does not
establish bus arbitration, physical timing or higher-level protocol correlation.

## Reproduction

Use a disposable checkout with uv 0.11.32. The [qualified revision](https://github.com/WIKKIwk/VirtRig/tree/ecec326e8378f9abe74340d6fa036aae70bc258c)
includes the runner control and peer disconnect tests. The benchmark
commands use loopback and test-owned endpoints. The IPP stress command needs the external CUPS tools
and a host without other `ippeveprinter` processes. The default connection burst
can return nonzero on hosts with limited listen queues. Inspect the recorded
errors before interpreting the result.

```sh
uv sync --locked --dev --python 3.12
uv run --no-sync python -m pytest -q -rs
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy src tests

uv sync --locked --dev --extra printing --extra printing-ipp --python 3.12
uv run --no-sync python -m pytest -q -rs
uv run --no-sync mypy src tests examples scripts
uv run --no-sync python scripts/lifecycle_stress.py --cycles 1000 --trials 100
uv run --no-sync python scripts/lifecycle_stress.py --cycles 30000 --trials 500
uv run --no-sync python -m scripts.runner_resource_check
uv run --no-sync python scripts/printing_stress_qualification.py --zpl-jobs 1000 --escpos-jobs 1000 --ipp-jobs 100
uv run --no-sync python scripts/soak_benchmark.py --mode stress -o artifacts/ramp.json
uv run --no-sync python scripts/soak_benchmark.py --mode stress --connect-window 50 -o artifacts/traffic.json
uv run --no-sync python scripts/soak_benchmark.py --mode soak --duration-seconds 3600 --interval-seconds 60 -o artifacts/soak.json
uv run --no-sync python scripts/soak_benchmark.py --mode soak --duration-seconds 3600 --interval-seconds 60 --no-tracemalloc -o artifacts/native.json
```

Physical COM ports, signed drivers, hardware CAN buses, production queues and
arbitrary third-party plugin cleanup are outside this evidence. The review
also leaves interrupted-job media accounting and the existing repeated-key
replay cursor policy unchanged.
