[English](README.md) · [简体中文](README.zh-CN.md)

# Window Guard for ZoneDeck

When you step away from your Windows PC, hide your workspace with ZoneDeck to lock selected apps silently. Window Guard asks for a PIN only when a protected window reappears.

| 1 · Hide the workspace | 2 · Reopen an app | 3 · Check the outcome |
| --- | --- | --- |
| [![DemoNotes running and silently locked](docs/demo/silent-lock.png)](docs/demo/silent-lock.png) | [![PIN prompt for DemoNotes](docs/demo/pin-prompt.png)](docs/demo/pin-prompt.png) | [![Local log showing a failed attempt, cancellation and successful retry](docs/demo/activity.png)](docs/demo/activity.png) |

Real screenshots of the v1.2.0 light theme (Simplified Chinese), captured on an isolated Windows desktop with test data and simulated ZoneDeck events. Click to enlarge.

## Quick start

```text
Follow the Quick start at https://github.com/wind127/window-guard-zonedeck to verify and extract the v1.3.0 OneClick ZIP in an empty private folder, run setup to detect ZoneDeck, download and verify the portable edition if missing, start it if needed, and report the connection check exit code and program path without asking for my PIN.
```

Setup uses Windows PowerShell 5.1, included with **Windows 10 or 11 x64**. You can start without Window Guard, ZoneDeck or Python installed. Setup requires neither administrator privileges nor a PIN.

These links become available when [v1.3.0](https://github.com/wind127/window-guard-zonedeck/releases/tag/v1.3.0) is published. Choose one ZIP.

- [OneClick ZIP (recommended)](https://github.com/wind127/window-guard-zonedeck/releases/download/v1.3.0/WindowGuardZD-1.3.0-OneClick.zip) downloads and verifies the full package as needed.
- [Full portable ZIP for Windows x64](https://github.com/wind127/window-guard-zonedeck/releases/download/v1.3.0/WindowGuardZD-1.3.0-windows-x64.zip) includes the app and setup scripts. Setup still needs Internet access if ZoneDeck is missing.

To [verify either ZIP manually](#verify-a-zip-manually) before extracting, download [SHA256SUMS.txt](https://github.com/wind127/window-guard-zonedeck/releases/download/v1.3.0/SHA256SUMS.txt).

1. In File Explorer, right-click the ZIP and choose **Extract All**. Use an empty, private, writable folder outside synced storage.
2. Open the extracted folder and double-click **`Deploy.cmd`**. You can also run it from the root of a source checkout. Setup reuses a running ZoneDeck or finds and starts an existing copy. If missing, it downloads and verifies the portable edition first. ZoneDeck may open its first-run wizard.
3. **Exit code `0`** means the tray components and ZoneDeck connection are ready. Setup prints the path to `WindowGuardZD.exe`. You decide when to enable protection.

**Upgrading from v1.2.0 or earlier?** You can keep using the old copy. Setup leaves existing programs and settings in place. Deploy into a new empty folder. After the check passes, exit the old version and back up its entire `data/` folder. Before starting the new version, copy this backup next to the new `WindowGuardZD.exe` to keep your PIN, app list and activity history.

**To enable protection**, configure a workspace you can hide in ZoneDeck. Exit upstream Window Guard if running, then double-click `WindowGuardZD.exe`. On first launch, an existing Window Guard profile supplies a copy of your app list and PIN verifier. Otherwise the list is empty and you set your own PIN.

### Try it with a non-sensitive window

1. Check for **ZoneDeck 已连接** (connected). If needed, select **设置 PIN** to set a 4–12 digit PIN. Once set, the button reads **更改 PIN** (change PIN). Open a test app. Select **保护应用** (protected apps) in the left sidebar, click **添加应用** (add app) and select its window. The list uses icons from local executables when available and falls back to bundled Microsoft Fluent icons.
2. Hide the workspace using the configured ZoneDeck shortcut or double-click the middle mouse button if enabled. All listed apps lock silently. Check the **已上锁** count to see how many apps are locked. You can also use **立即静默上锁** to lock directly.
3. Bring the test window back. Cancel the PIN prompt and confirm the window stays hidden. Reopen it and enter the correct PIN to unlock just that app. An incorrect PIN shows an error in the prompt. Three consecutive mistakes pause retries for 15 seconds.
4. Open **触发记录** (activity) from the left sidebar or tray to check the time, executable, event and result. Select **失败** (failed) to find incorrect PIN attempts. Choose **全部** (all) to see all events again. **收起到托盘** hides the dashboard and keeps protection running. Choose **退出** to quit.

## What counts as a trigger?

| Action | Expected behavior |
| --- | --- |
| Hide the workspace | The read-only ZoneDeck status changes to hidden. All listed apps lock, including those outside this workspace. |
| Minimize one window or change workspaces | No lock unless ZoneDeck reports a hidden workspace. If there is nothing to hide, use the manual lock. |
| Restore the workspace | Each protected app showing a window can prompt separately. ZoneDeck's own password still applies if configured. |
| Launch an already running app | A newly visible main window can trigger a prompt. If no window appears, use **解锁所选应用** (unlock selected). Restore windows held by ZoneDeck through ZoneDeck itself. |
| Exit a previously locked app | It locks again after all matching processes exit. Background processes can delay this. |

## Local data and limits

The activity view loads the latest 200 entries from the last 30 local calendar days. Filters apply only to those entries. **全部** (all) includes lock and reopen events. **成功** (successful), **失败** (failed) and **已取消** (canceled) show matching verification results. Use **打开日志目录** (open log folder) to access the full daily logs in `data/history/guard-history-YYYY-MM-DD.jsonl`.

No PINs, window titles, screenshots or typed text are logged. The **entire `data/` folder is private**, including the PIN verifier and executable paths in `config.json`. Keep it out of bug reports and distribution archives.

This is a visual privacy aid for short breaks. A window may flash briefly, and an automatic popup can count as a reopen. Logs cannot identify a person. If the ZoneDeck connection drops, existing locks stay in effect but new hide events can be missed. Elevated windows may resist hiding. Anyone with sufficient local access can stop the app or edit its files. Use **Win + L** for unattended confidential work.

## Setup options and troubleshooting

Setup looks for the app next to the scripts and in `WindowGuardZD\`. If missing, it downloads the full v1.3.0 ZIP and `SHA256SUMS.txt` from the release page. It requires exactly one checksum matching the ZIP filename, verifies the archive, then checks `WindowGuardZD.exe` and the contents of `_internal\` against the digest pinned in the script.

Setup checks installed and common portable locations for ZoneDeck. If none is found, it downloads [ZoneDeck 4.0.0 portable](https://github.com/IvanHanloth/ZoneDeck/releases/tag/v4.0.0), verifies the SHA-256 checksum and extracts it into `ZoneDeck\` next to `WindowGuardZD.exe`.

If ZoneDeck is running but unresponsive, setup retries without starting a second instance. Discovery skips incomplete or unverified copies. Before launch, setup checks both `ZoneDeck.exe` and `config.exe` against the official 4.0.0 hashes or accepts signed 4.x updates from the same publisher. An invalid explicit path or an occupied download destination stops setup without overwriting existing files.

To capture the exit code, open PowerShell in the script folder. If your portable ZoneDeck is stopped and stored elsewhere, append `-ZoneDeckPath "$HOME\Apps\ZoneDeck\ZoneDeck.exe"` to the first line using your own path.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\deploy.ps1
$LASTEXITCODE
```

| Exit code | Meaning and next step |
| --- | --- |
| `0` | Check passed. Start `WindowGuardZD.exe` when ready to protect apps. |
| `1` | Setup failed. Check the reported folder permissions, download or checksum error. |
| `2` | App resources are missing. Keep the entire `_internal` folder alongside the executable. |
| `3` | ZoneDeck did not respond. Check that it is running, finish first-run setup and retry. |

### Run only the read-only check

Run this command in the folder containing `WindowGuardZD.exe`. The check runs without downloading files, starting ZoneDeck, opening windows or reading your profile. It returns `3` if ZoneDeck is offline.

```powershell
(Start-Process .\WindowGuardZD.exe -ArgumentList "--check","--require-zone" -Wait -PassThru -WindowStyle Hidden).ExitCode
```

### Verify a ZIP manually

Save your ZIP and `SHA256SUMS.txt` together and open PowerShell in that folder. For the full package, change the filename on the first line to `WindowGuardZD-1.3.0-windows-x64.zip`. Extract only after you see `SHA-256 OK`. The app is unsigned and Windows may display an unknown publisher warning.

```powershell
$zip = "WindowGuardZD-1.3.0-OneClick.zip"
& {
    $rows = @(Get-Content -LiteralPath .\SHA256SUMS.txt -ErrorAction Stop | Where-Object { ($_ -split '\s+', 2)[1] -eq $zip })
    if ($rows.Count -ne 1) { throw "Expected one checksum for $zip" }
    $hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256 -ErrorAction Stop).Hash
    if ($hash -ne ($rows[0] -split '\s+')[0]) { throw "SHA-256 mismatch" }
    "SHA-256 OK"
}
```

## Run from source

From PowerShell with Git and 64-bit Python 3.10–3.12 including Tk, run these commands.

```powershell
git clone https://github.com/wind127/window-guard-zonedeck.git
cd window-guard-zonedeck
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r versions.txt
.\.venv\Scripts\python.exe linked_guard.py --check --require-zone
$LASTEXITCODE
```

The exit codes match the portable check above. To start the UI, run `.\.venv\Scripts\pythonw.exe linked_guard.py`.

## Build and test

After installing the source dependencies above, run `.\build.ps1 -Python .\.venv\Scripts\python.exe` in PowerShell 7. It runs the unit tests, a GUI test on a separate non-input desktop and a packaged self-check. Output goes to `build\dist\WindowGuardZD`, including `Deploy.cmd` and `deploy.ps1`. Keep `_internal` alongside the executable. Use a fresh `-BuildRoot` for each build. The entry point for this edition is `linked_guard.py`.

## Credits

Based on [Window Guard v0.6.1](https://github.com/Gexos/window-guard/tree/v0.6.1) by Giorgos Xanthopoulos (Gexos). Its original module and artwork retain their [MIT license](LICENSE). This independent edition adds the ZoneDeck status listener, silent locking and local activity history. [ZoneDeck](https://github.com/IvanHanloth/ZoneDeck) runs separately. See [third-party notices](THIRD_PARTY.md).
