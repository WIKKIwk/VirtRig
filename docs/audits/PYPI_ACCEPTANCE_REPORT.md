# Independent PyPI Acceptance Audit Report (`virtrig==0.3.0rc1`)

- **Date:** 2026-12-05
- **Package under test:** `virtrig==0.3.0rc1` installed directly from PyPI (`https://pypi.org/project/virtrig/`)
- **Execution environment:** Isolated virtual environments under `/tmp/` completely outside the source repository (`/Users/...` repo excluded from `sys.path`), macOS (`Darwin 27.3.0 arm64`), Python `3.12.13` (and negative check on Python `3.9.6`)
- **Command used:** `python -m pip install --no-cache-dir "virtrig==0.3.0rc1"` (wheel) and `--no-binary virtrig` (sdist)

---

## 1. Provenance & Distribution Verification

| Check | Result | Actual Evidence |
| :--- | :---: | :--- |
| PyPI JSON metadata (`pypi.org/pypi/virtrig/0.3.0rc1/json`) | **PASS** | `Name: virtrig`, `Version: 0.3.0rc1`, `License: Apache-2.0`, `Requires-Python: >=3.11` |
| Wheel SHA-256 provenance | **PASS** | `5a4b90f89d6233c218a48808553592576c747aa3a0ded8073a37a0dfead020b0` (exact match with GitHub Pre-Release `v0.3.0-rc.1`) |
| Sdist SHA-256 provenance | **PASS** | `ede815807e205b90fea9abdd92ebe7a471bb8636569f4078811f3ab09c3baa29` (exact match) |
| Reproducible build from PyPI sdist | **PASS** | `pip install --no-binary virtrig virtrig==0.3.0rc1` built a wheel with the **identical** SHA-256 (`5a4b90f89d6233c218a48808553592576c747aa3a0ded8073a37a0dfead020b0`) |
| `Requires-Python: >=3.11` enforcement | **PASS** | System Python `3.9.6` cleanly rejected install (`No matching distribution found`) |
| Dependency resolution | **PASS** | Installed 8 clean wheels (`pydantic==2.14.4`, `pydantic-core==2.50.5`, `pymodbus==3.16.3`, `pyyaml==6.0.4`, `annotated-types==0.8.0`, `typing-extensions==4.16.0`, `typing-inspection==0.4.5`, `virtrig==0.3.0rc1`) |
| Import isolation | **PASS** | `virtrig.__file__` resolved inside `/tmp/virtrig-pypi-acceptance/lib/python3.12/site-packages/virtrig/__init__.py` |

---

## 2. Functional Acceptance Matrix

| Area | Result | Notes & Observed Behavior |
| :--- | :---: | :--- |
| CLI: `virtrig --help`, `plugins --json` | **PASS** | Listed `generic_tcp`, `modbus_tcp`, `mt_sics` and all 5 framers |
| CLI: `virtrig validate`, `run --duration`, `scenario` | **PASS** | Validated & ran user-authored YAML outside repo cleanly |
| CLI: `virtrig --version` | **FAIL (Defect #3)** | Exited with code `2`: `error: the following arguments are required: command` |
| README Quick Start outside repo | **FAIL (Defect #2)** | `virtrig validate examples/profiles/generic_tcp.yaml` failed with `FileNotFoundError` because `examples/` is not shipped in the wheel and no `virtrig init` command exists. README also still states VirtRig is unpublished on PyPI. |
| `pytest11` plugin auto-discovery | **PASS** | `pytest 9.2.0` auto-loaded `plugins: virtrig-0.3.0rc1` |
| `pytest` sync fixture (`virtrig_sync`) | **PASS** | Works out-of-the-box without `pytest-asyncio` |
| `pytest` async fixtures under default `pytest-asyncio` `Mode.STRICT` | **FAIL (Defect #1)** | `virtrig_modbus_plc`, `virtrig_mt_sics_scale`, and `virtrig_harness` failed setup with `ERROR: requested an async fixture ... with no plugin or hook that handled it` even when the test was marked `@pytest.mark.asyncio` (worked only with `-o asyncio_mode=auto`). |
| Generic TCP simulation (real socket) | **PASS** | Verified stateful `READ?` increment over real loopback `socket.create_connection` |
| Modbus TCP interoperability (independent `pymodbus` async + sync clients) | **PASS** | Verified `write_registers` + `read_holding_registers` via `AsyncModbusTcpClient` and synchronous `ModbusTcpClient` |
| MT-SICS interoperability (raw TCP client) | **PASS** | Verified `S`, `T`, and net-zero `S` with exact 10-character right-aligned CRLF format |
| Fault injection & connection recovery | **PASS** | Verified Modbus `protocol_error` (`DEVICE_BUSY` `0x06`) and true OS `connection_refused` (`ConnectionRefusedError`) + same-port recovery |
| Concurrent multi-device isolation | **PASS** | Generic TCP + Modbus TCP + MT-SICS bound 3 distinct ephemeral ports and responded concurrently |
| Resource cleanup | **PASS** | `len(asyncio.all_tasks())` returned to baseline after `SimulationHarness` exit |
| Invalid configuration handling | **PASS** | Cross-reference typo (`device_id: missing`) rejected with clear Pydantic `ValidationError` |

---

## 3. Confirmed External-User Defects Discovered

### Defect #1 (High) — Async `pytest11` fixtures break under default `pytest-asyncio` `Mode.STRICT`
- **Root cause:** `src/virtrig/testing/pytest_plugin.py` decorated async fixtures (`virtrig_harness`, `virtrig_modbus_plc`, `virtrig_mt_sics_scale`) with plain `@pytest.fixture`. Inside VirtRig's own repo this passed because `pyproject.toml` sets `asyncio_mode = "auto"`. Outside the repo, `pytest-asyncio` defaults to `Mode.STRICT`, which ignores async fixtures unless decorated with `@pytest_asyncio.fixture`.
- **Established solution:** Follow the official `pytest-asyncio` plugin authoring documentation: conditionally decorate async fixtures with `pytest_asyncio.fixture` when `pytest_asyncio` is importable, while keeping synchronous `virtrig_sync` decorated with `@pytest.fixture` so environments without `pytest-asyncio` continue to work with zero errors.

### Defect #2 (Medium) — README Quick Start cannot run outside the git repository
- **Root cause:** `README.md` points users to `examples/profiles/generic_tcp.yaml` (present in git/sdist, absent from installed wheels) and still says VirtRig is not published on PyPI.
- **Established solution:** Add a lightweight `virtrig init <protocol> [-o file.yaml]` CLI command using bundled starter templates inside the package (`src/virtrig/templates/` or Python data), and update `README.md` with working PyPI installation (`pip install "virtrig==0.3.0rc1"`) and self-contained commands that succeed in any empty directory.

### Defect #3 (Low-Medium) — Missing `virtrig --version` CLI flag
- **Root cause:** `argparse.ArgumentParser` in `src/virtrig/cli.py` did not register `action="version"`.
- **Established solution:** Register `-V` / `--version` using standard-library `argparse` `action="version"` displaying `f"%(prog)s {__version__}"`.
