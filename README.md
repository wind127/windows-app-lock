[English](README.md) · [简体中文](README.zh-CN.md)

# Window Guard

Stepping away from a shared Windows PC? Press **Ctrl + Alt + Q** to hide and lock selected apps, then enter your PIN once to restore all their windows.

| 1 · Hide two apps | 2 · Enter one PIN | 3 · Check the result |
| --- | --- | --- |
| [![DemoNotes and DemoMail are running but both locked](docs/demo/silent-lock.png)](docs/demo/silent-lock.png) | [![A single PIN prompt offers to unlock both apps](docs/demo/pin-prompt.png)](docs/demo/pin-prompt.png) | [![Local activity shows a failed attempt, cancellation and successful retry](docs/demo/activity.png)](docs/demo/activity.png) |

Click to enlarge. These v2.0.0 screenshots show the actual Simplified Chinese interface on an isolated Windows desktop with two test windows and simulated tray events.

## Quick start

```text
Follow https://github.com/wind127/windows-app-lock#quick-start to download the v2.0.1 OneClick ZIP and SHA256SUMS.txt into a new private folder, verify the ZIP, extract it, run .\Deploy.cmd --check and report the executable path and exit code without changing my open windows or asking for my PIN.
```

**Windows 10 or 11 x64** · Uses the built-in Windows PowerShell 5.1. No separate Python installation or ZoneDeck needed. If you used an earlier version, [migrate your profile](#upgrade-from-an-earlier-version) before opening the new app.

1. Download the [one-click ZIP](https://github.com/wind127/windows-app-lock/releases/download/v2.0.1/WindowGuard-v2.0.1-OneClick.zip), check its SHA-256 against [SHA256SUMS.txt](https://github.com/wind127/windows-app-lock/releases/download/v2.0.1/SHA256SUMS.txt) and extract it into a new private, writable folder outside synced storage.
2. Double-click **`Deploy.cmd`**. It downloads the portable ZIP, verifies its SHA-256 against `portable.txt`, extracts it to `WindowGuard\` and starts the app after a successful self-check. Look for the dashboard or the shield in your system tray.
3. Choose **设置 PIN** (set PIN) if needed and enter 4–12 digits. In **保护应用** (protected apps), choose **添加应用** (add app) to select a window from each of two running apps.

**Offline setup** · Download the [complete portable ZIP](https://github.com/wind127/windows-app-lock/releases/download/v2.0.1/WindowGuard-v2.0.1-windows-x64.zip) and check its SHA-256. Extract it and run `WindowGuard\WindowGuard.exe`, keeping `_internal` intact. Alternatively, put the unopened ZIP next to the one-click `Deploy.cmd` under its original name and run the launcher.

### Install and check without opening the app

Paste this into PowerShell in a private, writable folder. It stops if `WindowGuard-v2.0.1` already exists. The one-click launcher installs files as needed, then runs the read-only application check. Expect exit code `0` and the executable path. No PIN or desktop interaction is needed.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $url = 'https://github.com/wind127/windows-app-lock/releases/download/v2.0.1'
    $name = 'WindowGuard-v2.0.1-OneClick.zip'
    $dir = (New-Item -ItemType Directory -Path '.\WindowGuard-v2.0.1').FullName
    $zip = Join-Path $dir $name
    $sums = Join-Path $dir 'SHA256SUMS.txt'
    Invoke-WebRequest -UseBasicParsing "$url/$name" -OutFile $zip
    Invoke-WebRequest -UseBasicParsing "$url/SHA256SUMS.txt" -OutFile $sums
    $sha = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
    $pattern = '^' + $sha + '\s+\*?' + [regex]::Escape($name) + '$'
    if (!(Select-String -LiteralPath $sums -Pattern $pattern -Quiet)) { throw 'SHA-256 mismatch' }
    Expand-Archive -LiteralPath $zip -DestinationPath $dir
    & (Join-Path $dir 'Deploy.cmd') --check
    if ($LASTEXITCODE -ne 0) { throw "Self-check failed ($LASTEXITCODE)" }
    Write-Output "Exit code $LASTEXITCODE"
    (Get-Item -LiteralPath (Join-Path $dir 'WindowGuard\WindowGuard.exe')).FullName
}
```

### Try it with two non-sensitive windows

Press **Ctrl + Alt + Q** or single-click the tray icon. Both windows should disappear without a prompt. Repeat and choose **取消** (cancel) to confirm they stay hidden. Try again, enter your PIN once and select **解锁全部** (unlock all). Both windows should return.

Double-click the tray icon to open settings or right-click it for the menu. **触发记录** shows activity. **收起到托盘** keeps protection active. Choose **退出** to quit.

## What counts as a trigger?

| Action | Expected behavior |
| --- | --- |
| Press the shortcut or single-click the tray icon while any app is unlocked | Hide the protected windows and lock all listed apps. **立即上锁** also locks them. |
| Press again, click again or select **解锁全部** | One correct PIN unlocks **all** currently locked apps, even if you only need one. Window Guard restores the windows it hid. It won't restart apps you've closed. |
| Bring back any locked app | A visible main window prompts for the same unlock-all PIN. If no window appears, use **解锁全部** in the dashboard. |
| Cancel or enter the wrong PIN | All locks remain in place. Three consecutive mistakes pause retries for 15 seconds. |
| Close and reopen an app | Unlocked apps stay unlocked until you lock the group again. Reopening a locked app still requires a PIN. |
| An extra Edge window appears while locked | Window Guard restores the original windows first. If an original window from the same Edge process can still be restored, the extra window stays minimized on the taskbar with its tabs intact. |

## Local data and limits

The activity view loads the latest 200 entries from the last 30 local calendar days. Filters apply only to those entries. **全部** (all) includes lock and reopen events. **成功** (successful), **失败** (failed) and **已取消** (canceled) show matching verification results. Use **打开日志目录** (open log folder) to access the full daily logs in `data/history/guard-history-YYYY-MM-DD.jsonl`.

On first launch without a local `data/config.json`, Window Guard copies the app list and PIN verifier from the original Window Guard profile if available. The two profiles then remain independent.

No PINs, window titles, screenshots or typed text are logged. The **entire `data/` folder is private**, including the PIN verifier and executable paths in `config.json`. Keep it out of bug reports and distribution archives.

This is a visual privacy aid for short breaks. A window may flash briefly, and an automatic popup can count as a reopen. Logs cannot identify a person. Elevated windows may resist hiding. Anyone with sufficient local access can stop the app or edit its files. Use **Win + L** for unattended confidential work.

## Setup options and troubleshooting

The **全局快捷键** (global shortcut) menu in the lower left offers **Ctrl + Alt + Q** (default), **Ctrl + Q**, **Ctrl + Shift + F11** or off. If another program uses your shortcut, choose a different one. Some apps use **Ctrl + Q** to quit. The tray icon works with the shortcut disabled.

### Check an existing installation

Open PowerShell in the folder containing `WindowGuard.exe` and run `.\Deploy.cmd --check`, then `$LASTEXITCODE`. The portable launcher uses local files only. It does not start another instance in the same session. The outer one-click launcher checks the existing program files before reuse. If they differ or the installation is incomplete, extract the package to a fresh folder.

### Upgrade from an earlier version

Restore any windows hidden by ZoneDeck or another tool before quitting those tools. Unlock your apps and exit the old Window Guard normally from its tray menu. The standalone edition will refuse to start while the old edition is running.

To prepare the new folder without launching the app, extract the portable ZIP or run `.\Deploy.cmd --check` from the one-click folder. Back up the old app's entire `data/` folder. Before first launch, copy the backup next to the new `WindowGuard.exe` in a fresh folder to keep your PIN, app list and history. Use the new build's `_internal`. The launcher leaves the old programs installed. Use the new launcher instead of any old shortcut that also starts ZoneDeck.

## Run from source

**Interface language.** Source builds use Simplified Chinese for Chinese Windows display languages and English otherwise. Double-click the tray icon and use **Language** above **Global hotkey** to select **System default**, **简体中文** or **English**. The change takes effect immediately and is saved in `data/config.json`. The activity view translates existing records without rewriting the logs. The v2.0.1 downloads above still use the Chinese interface.

Use a source folder containing `standalone_guard.py` and 64-bit Python 3.11–3.12 with Tk. In PowerShell, run the following commands.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r versions.txt
.\.venv\Scripts\python.exe standalone_guard.py --check
$LASTEXITCODE
```

Expect `0`. To open the app from source, run `.\.venv\Scripts\pythonw.exe standalone_guard.py`.

## Build and test

Install the [source dependencies](#run-from-source) first. In PowerShell 7, run the build from the source folder.

```powershell
.\build.ps1 -Python .\.venv\Scripts\python.exe
.\build\dist\WindowGuard\Deploy.cmd --check
$LASTEXITCODE
```

The build runs unit tests, GUI tests on a separate non-input desktop and a packaged self-check. The default output is `build\dist\WindowGuard\WindowGuard.exe`. Use a fresh `-BuildRoot` for each build and adjust the check path accordingly.

## Credits

Based on [Window Guard v0.6.1](https://github.com/Gexos/window-guard/tree/v0.6.1) by Giorgos Xanthopoulos (Gexos). Its original module and artwork retain their [MIT license](LICENSE). This standalone edition adds a global shortcut, tray controls, a single PIN check for all locked apps and local activity history. See [third-party notices](THIRD_PARTY.md).
