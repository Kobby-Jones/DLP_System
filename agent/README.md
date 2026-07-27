# Endpoint Agent

A lightweight desktop agent that monitors user activity on an endpoint and streams events to the
backend over REST. Stdlib-first: it runs with only `requests`; optional libraries enable extra
collectors and degrade gracefully when absent.

## Collectors

| Collector | Signal | Implementation |
|---|---|---|
| Filesystem | file access, file copy, cloud upload | Polls monitored folders (stdlib). Writes into a configured cloud-sync folder are treated as cloud uploads. |
| USB | usb_insert | Diffs removable mounts (needs `psutil`). |
| Clipboard | clipboard | Detects clipboard changes; reports size only, never content (needs `pyperclip`). |
| Print | print | Watches an optional print drop-folder (OS-limited — see below). |
| Email | email_attachment | Watches an optional email drop-folder (OS-limited — see below). |

### OS limitations (honest note)
Generic, cross-platform interception of **print jobs** and **email attachments** isn't possible
without OS-specific hooks (Windows print-spooler APIs, Outlook/MAPI add-ins, mail-client plugins).
As the proposal permits, the agent implements the closest realistic alternative: configurable
"drop folders" fed by a print-to-folder driver or a mail-client save-attachments rule. USB and
clipboard need optional libraries; without them those collectors disable themselves and the agent
keeps running.

Privacy: the agent never ships document contents. It sends event metadata (action, channel, sizes,
filename, timing) and a filename-based sensitivity estimate.

## Configure & run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # requests (+ optional psutil, pyperclip)

export DLP_BACKEND_URL="http://localhost:8000"
export DLP_ENROLLMENT_SECRET="change_me"          # must match backend AGENT_ENROLLMENT_SECRET
export DLP_USER_EMAIL="admin@dlpsystem.com"        # the account this device belongs to
export DLP_MONITORED_FOLDERS="/home/user/Documents:/home/user/Downloads"
export DLP_CLOUD_FOLDERS="/home/user/OneDrive"      # optional
export DLP_PRINT_FOLDER="/home/user/.dlp/print"     # optional
export DLP_EMAIL_FOLDER="/home/user/.dlp/email"     # optional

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
