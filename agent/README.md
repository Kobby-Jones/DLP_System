# Endpoint Agent

A lightweight desktop agent that monitors user activity on an endpoint and streams events to the
backend over REST. Stdlib-first: it runs with only `requests`; optional libraries enable extra
collectors and degrade gracefully when absent.

## Collectors

| Collector | Signal | Implementation |
|---|---|---|
| Filesystem | file access, file copy, cloud upload | Polls monitored folders (stdlib). Writes into a configured cloud-sync folder are treated as cloud uploads. |
| USB | usb_insert, file copy/access on the `usb` channel | Detects removable mounts **and watches what is written to them**, so files copied onto a stick are reported with their real paths. Mount discovery: `psutil` → Win32 `GetDriveTypeW` → POSIX automount roots → pinned `usb_extra_mounts`. Works without `psutil`. |
| Clipboard | clipboard | Detects clipboard changes; reports size only, never content (needs `pyperclip`). |
| Print (spooler) | print | Reads the OS print spooler directly — `winspool.drv` via ctypes on Windows, CUPS CLI on POSIX. No driver, no `pywin32`. |
| Print (drop folder) | print | Legacy fallback: watches an optional print drop-folder. Superseded by the spooler collector. |
| Email | email_attachment | Watches an optional email drop-folder (OS-limited — see below). |

### Why USB needs content monitoring, not just insertion
Detecting that a drive appeared says nothing about the payroll workbook dragged onto it thirty
seconds later. Because the filesystem collector only walks `monitored_folders`, and a USB mount
point isn't knowable until the drive is plugged in, copies to removable media used to be invisible —
which meant policies matching `destination: usb` could never fire. The USB collector now watches
each mounted volume itself, and every event carries `paths`, so a BLOCK decision quarantines the
copy **off** the stick exactly as it does for a local folder.

External USB hard disks are handled too. `GetDriveTypeW` answers "is the *media* removable?",
so a sealed external disk reports `DRIVE_FIXED` exactly like the internal system disk — which used
to leave the largest exfiltration device in a typical office unmonitored. Any drive Windows calls
fixed is therefore asked one further question via `IOCTL_STORAGE_QUERY_PROPERTY`: which bus is it
really on? USB, FireWire, SD and MMC are treated as removable; internal SATA/NVMe disks are left
alone. The query opens the volume with zero desired access, so it needs no admin rights and cannot
read user data.

If a drive still isn't picked up (an unusual enclosure that refuses the query), pin it with
`usb_extra_mounts = E:\` in `agent.ini`.

### Printing is the one channel the agent can genuinely veto
A print job sits in the spooler queue between "user pressed Print" and "paper comes out". With
`print_hold_enabled` on (the default), the collector pauses each job as it enters the queue and the
enforcement layer either cancels it outright on BLOCK or releases it for anything else. That is
prevention, not after-the-fact containment — at the cost of up to one `poll_interval` of latency on
every print. Set `print_hold_enabled = false` to remove the delay; jobs are then still monitored and
alerted on, but a BLOCK may arrive after the page has printed.

Fail-open by design: a held job is released automatically after `print_max_hold_seconds` (default
60) and on agent shutdown, so an unreachable server can never leave someone unable to print.

### OS limitations (honest note)
Generic, cross-platform interception of **email attachments** isn't possible without client-specific
hooks (Outlook/MAPI add-ins, mail-client plugins). As the proposal permits, the agent implements the
closest realistic alternative: a configurable "drop folder" fed by a mail-client save-attachments
rule. Printing no longer needs this workaround — the spooler collector above is the real thing.
Clipboard monitoring needs `pyperclip`; without it that collector disables itself and the agent
keeps running.

Privacy: the agent never ships document contents. It sends event metadata (action, channel, sizes,
filename, timing), a SHA-256 content hash per file, and a filename-based sensitivity estimate.
Absolute paths stay on the workstation — they are kept locally only so enforcement knows what to
quarantine. The hashes let the server maintain a de-duplicated inventory of files it has seen, which
is what the dashboard's "Files scanned" figure counts.

## Configure & run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # requests (+ optional psutil, pyperclip)

export DLP_BACKEND_URL="http://localhost:8000"
export DLP_ENROLLMENT_SECRET="change_me"          # must match backend AGENT_ENROLLMENT_SECRET
export DLP_USER_EMAIL="admin@dlpsystem.com"        # the account this device belongs to
export DLP_MONITORED_FOLDERS="/home/user/Documents:/home/user/Downloads"
export DLP_CLOUD_FOLDERS="/home/user/OneDrive"      # optional
export DLP_EMAIL_FOLDER="/home/user/.dlp/email"     # optional
export DLP_PRINT_FOLDER="/home/user/.dlp/print"     # optional, legacy fallback

# USB + printing (all optional; these are the defaults)
export DLP_USB_SCAN_ENABLED="true"                  # watch files written to removable drives
export DLP_USB_EXTRA_MOUNTS="E:\\"                   # drives the OS misreports as fixed
export DLP_PRINT_SPOOLER_ENABLED="true"             # read the OS print spooler
export DLP_PRINT_HOLD_ENABLED="true"                # pause jobs until the decision arrives

python -m src.main
```

The agent enrolls (exchanging the enrollment secret for a device token), then polls its collectors,
enriches events, and delivers them in batches — buffering and retrying if the backend is briefly
unreachable, and sending periodic heartbeats.

## Tests
```bash
pytest -q      # 7 passed (collectors + orchestration, no network)
```

---

## Deploying to staff workstations (no terminal required)

Running `python -m src.main` in a terminal is fine for development, but a real
firm needs the agent to run by itself. Two launchers are built from the same
codebase.

### Option A — Windows Service (recommended for the firm)

Starts at boot **before anyone logs in**, keeps running after logout, restarts
itself on failure, and a standard user cannot stop it. This is what makes the
agent a control rather than an opt-in program: an agent staff can close does not
protect against the insider threat.

```bat
REM On a build machine (once):
packaging\build.bat            ->  dist\dlp-agent.exe, dist\dlp-agent-tray.exe

REM On each workstation:
1. Copy the dist folder to the machine
2. Edit agent.ini  (backend_url, enrollment_secret, user_email, folders)
3. Right-click install-agent.bat -> "Run as administrator"
```

Nothing else is needed — no Python install, no terminal, no per-user setup. The
agent enrolls itself and appears under **Devices** in the dashboard.

Manage it with `sc query DLPAgent`, or `uninstall-agent.bat` to remove.

### Option B — Tray application (best for demonstrations)

`dlp-agent-tray.exe` runs in the logged-in user's session with a status icon and
menu (status, device, queued events, open dashboard, view log, quit). No console
window. Put a shortcut in `shell:startup` to launch it at login.

Use this to *show* the agent working; use the service to actually enforce.

### Which to choose

| | Service | Tray |
|---|---|---|
| Starts before login | Yes | No |
| User can close it | No (needs admin) | Yes |
| Visible to staff | No | Yes |
| Clipboard monitoring | Limited* | Full |

\* A service runs as LOCAL SYSTEM and has no access to the interactive
desktop's clipboard. For full clipboard coverage run the tray app alongside the
service, or accept file/USB/print coverage only.

### Configuration

`agent.ini` sits beside the executable (template in `packaging/`). Environment
variables (`DLP_*`) override it, so support staff can change a setting without
editing the file. See `packaging/agent.ini.template` for every option.

### Logs

`C:\ProgramData\DLPAgent\agent.log` — rotating, 2 MB x 5 files. There is no
console when running as a service, so this is the place to look first.

### macOS and Linux

Same executable, different launcher: `deployment/com.dlpsystem.agent.plist`
(launchd) and `deployment/dlp-agent.service` (systemd). Both set
`DLP_CONFIG=/etc/dlp-agent/agent.ini` and restart automatically.