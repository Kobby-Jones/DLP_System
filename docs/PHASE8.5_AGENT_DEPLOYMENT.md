# Phase 8.5 — Agent Deployment (Service, Tray, Packaging)

The Phase 8 agent worked, but only by running `python -m src.main` in a terminal. That is not
deployable to an accounting firm: staff would have to keep a console open, and could close it at
will — which defeats the insider-threat protection the whole system is built around. This phase
makes the agent install and run by itself.

## What was built

### Shared runner (`src/runner.py`)
One startup path used by every launcher, so the console, service and tray app cannot drift apart.
It loads config, sets up logging, enrolls (retrying forever if the server is down), runs the poll
loop in a background thread, and stops cleanly with a final flush of buffered events. **A backend
outage is never fatal** — the workstation keeps monitoring and buffering.

### Windows Service (`src/service.py`)
The deployment answer for a real firm. A service:
- starts at boot, **before any user logs in**;
- keeps running after logout;
- restarts automatically on failure (configured via `sc failure`);
- **cannot be stopped by a standard user** — only an administrator.

That last point is the security argument: an agent an employee can terminate provides no
protection against the insider misuse the proposal targets.

### Tray application (`src/tray.py`)
Runs in the user's session with a status icon and menu — status, enrolled device, queued events,
open dashboard, view log, quit. No console window. This is the *demonstration* option: "it's
running, you just can't see it" is a weak thing to show a panel.

It is also the technically stronger option for **clipboard** monitoring, since a service running as
LOCAL SYSTEM has no access to the interactive desktop's clipboard.

### Configuration file (`packaging/agent.ini.template`)
Environment variables only work if you have a shell, so configuration moved to an `agent.ini` beside
the executable, with `DLP_*` environment variables still overriding it for support use. Malformed or
missing files fall back to defaults rather than preventing startup. `AgentConfig()` still reads only
the environment, so Phase 8 behaviour and tests are unchanged; `AgentConfig.load()` adds the file.

### File logging (`src/logging_setup.py`, `src/paths.py`)
A packaged agent has no console, so logs go to `C:\ProgramData\DLPAgent\agent.log` (rotating, 2 MB
× 5). Console output is added only when a terminal is actually attached. Paths resolve correctly
whether running from source or frozen, and from a service whose working directory is not its
install directory.

### Packaging (`packaging/`)
- `dlp-agent.spec` — PyInstaller spec building **two** executables from one codebase:
  `dlp-agent.exe` (service worker) and `dlp-agent-tray.exe` (windowed, `console=False`).
- `build.bat` — installs deps, builds both, stages `agent.ini` + installers into `dist/`.
- `install-agent.bat` — checks for administrator rights, refuses to run without `agent.ini`,
  **warns if the enrollment secret is still `change_me`**, registers the service, configures
  auto-restart, and starts it.
- `uninstall-agent.bat` — stops and removes the service.

### Cross-platform (`deployment/`)
`dlp-agent.service` (systemd, with `NoNewPrivileges`/`ProtectSystem` hardening) and
`com.dlpsystem.agent.plist` (launchd), both auto-restarting and reading `/etc/dlp-agent/agent.ini`.

## What deployment looks like for the firm

```
1. IT copies the dist folder to the workstation
2. Edits agent.ini once (server URL, enrollment secret, staff email, folders)
3. Runs install-agent.bat as Administrator
4. The agent enrolls itself and appears under Devices in the dashboard
```

No Python, no terminal, no per-user setup. For a 10–50 person firm this is realistic, and can be
pushed by Group Policy on a domain.

## A bug this phase caught

Writing the tests surfaced a genuine cross-platform defect in folder parsing: the original code
split on `os.pathsep`, which is `:` on POSIX — so a Windows path like `C:\Accounts` was split at the
drive letter into `['C', '\Accounts']`. Parsing now splits on `;`/`,` everywhere and treats `:` as a
separator only for POSIX-style lists. Two regression tests pin both platform styles.

## Testing steps

```bash
cd agent && source .venv/bin/activate && pytest -q     # 17 passed
```

Covers INI loading, environment precedence, missing/malformed files, Windows drive letters, POSIX
colon lists, secret redaction in logs, file logging, and the runner surviving a backend outage.

Building the executables requires Windows (PyInstaller produces native binaries), so `build.bat`
was verified structurally rather than executed in this Linux sandbox.

## Verification checklist

- [x] Config loads from `agent.ini`; environment variables override it.
- [x] Missing or malformed `agent.ini` falls back to defaults instead of failing to start.
- [x] Windows drive letters survive folder parsing (regression test).
- [x] The enrollment secret never appears in log output.
- [x] Logs write to a rotating file with no console attached.
- [x] The runner retries enrollment and keeps running when the backend is unreachable.
- [x] Service module imports cleanly on non-Windows (CI stays portable) and reports a clear message.
- [x] Installer refuses to run without admin rights or `agent.ini`, and warns on the default secret.
- [x] systemd unit and launchd plist provided; plist validated as well-formed XML.
- [x] Agent suite passes (17/17), including the 7 original Phase 8 tests unchanged.
