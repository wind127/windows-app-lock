[English](README.md) · [简体中文](README.zh-CN.md)

# Window Guard for ZoneDeck

When you step away from your Windows PC, hide your workspace with ZoneDeck to lock selected apps silently. Window Guard asks for a PIN only when a protected window reappears.

| 1 · Hide the workspace | 2 · Reopen an app | 3 · Check the outcome |
| --- | --- | --- |
| [![DemoNotes running and silently locked](docs/demo/silent-lock.png)](docs/demo/silent-lock.png) | [![PIN prompt for DemoNotes](docs/demo/pin-prompt.png)](docs/demo/pin-prompt.png) | [![Local log showing a failed attempt, cancellation and successful retry](docs/demo/activity.png)](docs/demo/activity.png) |

Real screenshots of the v1.2.0 light theme (Simplified Chinese), captured on an isolated Windows desktop with test data and simulated ZoneDeck events. Click to enlarge.

## Quick start

```text
Follow the Quick start at https://github.com/wind127/window-guard-zonedeck to download the v1.2.0 Windows ZIP and checksum, verify and extract it in a private folder, and report the read-only check exit code without changing my windows or requesting a PIN.
```

Use **Windows 10 or 11 x64**. Run [ZoneDeck 4.0.0](https://github.com/IvanHanloth/ZoneDeck/releases/tag/v4.0.0) separately and configure a workspace you can hide. Exit upstream Window Guard before starting this edition. Use a private, writable folder outside synced storage. On first launch, an existing Window Guard profile supplies a copy of your app list and PIN verifier. Otherwise the list is empty and you set your own PIN.

Download the [v1.2.0 portable Windows x64 ZIP](https://github.com/wind127/window-guard-zonedeck/releases/download/v1.2.0/WindowGuardZD-1.2.0-windows-x64.zip) and [SHA256SUMS.txt](https://github.com/wind127/window-guard-zonedeck/releases/download/v1.2.0/SHA256SUMS.txt) into the same empty folder. Python is included. This build is unsigned. Windows may display an unknown publisher warning. Open PowerShell there to verify, unpack and test.

```powershell
$zip = "WindowGuardZD-1.2.0-windows-x64.zip"
$expected = (Get-Content .\SHA256SUMS.txt -First 1).Split(" ")[0]
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $expected) { throw "SHA-256 mismatch" }
if (Test-Path .\WindowGuardZD) { throw "Choose an empty directory" }
Expand-Archive -LiteralPath $zip -DestinationPath .
$exe = (Resolve-Path .\WindowGuardZD\WindowGuardZD.exe).Path
(Start-Process $exe -ArgumentList "--check","--require-zone" -Wait -PassThru -WindowStyle Hidden).ExitCode
```

**0** means the tray components and ZoneDeck connection are ready. **2** indicates missing resources. **3** means ZoneDeck did not respond. The check opens no windows and reads no user profile. To start, double-click `WindowGuardZD.exe` in the extracted folder. Keep `_internal` next to it.

**Upgrading from a previous ZoneDeck edition?** After the check passes, exit the old version and back up its entire `data/` folder. Before starting the new version, copy `data/` next to the new `WindowGuardZD.exe` to keep your PIN, app list and activity history.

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

After installing the source dependencies above, run `.\build.ps1 -Python .\.venv\Scripts\python.exe` in PowerShell 7. It runs the unit tests, a GUI test on a separate non-input desktop and a packaged self-check. Output goes to `build\dist\WindowGuardZD`. Keep `_internal` alongside the executable. Use a fresh `-BuildRoot` for each build. The entry point for this edition is `linked_guard.py`.

## Credits

Based on [Window Guard v0.6.1](https://github.com/Gexos/window-guard/tree/v0.6.1) by Giorgos Xanthopoulos (Gexos). Its original module and artwork retain their [MIT license](LICENSE). This independent edition adds the ZoneDeck status listener, silent locking and local activity history. [ZoneDeck](https://github.com/IvanHanloth/ZoneDeck) runs separately. See [third-party notices](THIRD_PARTY.md).
