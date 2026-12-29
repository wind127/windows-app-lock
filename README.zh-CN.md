[English](README.md) · [简体中文](README.zh-CN.md)

# Window Guard

临时离开共用的 Windows 电脑时，按 **Ctrl + Alt + Q** 就能隐藏并锁定选好的应用，回来后输入一次 PIN 即可恢复全部窗口。

| 1 · 隐藏并锁定两个应用 | 2 · 只输入一次 PIN | 3 · 查看验证结果 |
| --- | --- | --- |
| [![笔记和邮件两个测试应用均在运行，均已上锁](docs/demo/silent-lock.png)](docs/demo/silent-lock.png) | [![一个 PIN 验证框可同时解锁两个应用](docs/demo/pin-prompt.png)](docs/demo/pin-prompt.png) | [![本机记录显示验证失败、取消和重试成功](docs/demo/activity.png)](docs/demo/activity.png) |

点击图片可放大。以上为 v2.0.0 简体中文界面截图，演示在隔离的 Windows 桌面上使用两个测试窗口，模拟托盘操作。

## 快速开始

```text
请按 https://github.com/wind127/windows-app-lock/blob/main/README.zh-CN.md#快速开始 在新建的个人目录下载 v2.1.0 一键部署包和 SHA256SUMS.txt，校验通过后解压，运行 .\Deploy.cmd --check 并报告程序路径和退出码，保持当前窗口不变，无需询问我的 PIN。
```

**适用于 Windows 10 / 11 x64**，使用系统自带的 Windows PowerShell 5.1，无需另装 Python 或 ZoneDeck。

**从旧版升级？** 先恢复隐藏的窗口，解锁应用并退出旧版。跳过下面的全新安装步骤，按[只部署和自检](#只部署和自检暂不打开界面)运行 `Deploy.cmd --check`。确认退出码为 `0` 后，[备份并迁移旧版的 `data/` 目录](#从旧版升级)，**完成后再首次启动新版**。

### 全新安装

1. 下载[一键部署包](https://github.com/wind127/windows-app-lock/releases/download/v2.1.0/WindowGuard-v2.1.0-OneClick.zip)，按 [SHA256SUMS.txt](https://github.com/wind127/windows-app-lock/releases/download/v2.1.0/SHA256SUMS.txt) 核对 SHA-256，解压到一个新建的、仅自己可写且未开启云同步的目录。
2. 双击 **`Deploy.cmd`**。脚本自动下载完整便携包，按 `portable.txt` 中的 SHA-256 校验，解压至同级 `WindowGuard\`，自检通过后启动程序。出现主界面或系统托盘的盾牌图标即表示启动成功。
3. 若尚未设置 PIN，点击 **设置 PIN**，自行输入 4 至 12 位数字。进入 **保护应用**，点 **添加应用**，分别选择两个正在运行的应用窗口。

**界面语言**　Window Guard 默认跟随 Windows 显示语言，中文系统使用简体中文，其他系统使用英文。双击托盘图标打开设置，在左侧「全局快捷键」上方的「语言 / Language」中选择「跟随系统」「简体中文」或「English」。选择立即生效并保存到 `data/config.json`。触发记录随界面切换语言，原始日志保持不变。

**离线部署**可以直接下载[完整便携包](https://github.com/wind127/windows-app-lock/releases/download/v2.1.0/WindowGuard-v2.1.0-windows-x64.zip)，核对 SHA-256 并解压，保留完整的 `_internal` 目录，运行 `WindowGuard\WindowGuard.exe`。也可以把完整 ZIP 原名放在一键部署包的 `Deploy.cmd` 旁边，直接双击脚本。

### 只部署和自检，暂不打开界面

在个人可写目录打开 PowerShell，粘贴以下命令。如果已存在 `WindowGuard-v2.1.0` 目录，脚本会停止，避免覆盖。首次运行会写入部署文件，随后执行程序的只读自检。预期输出退出码 `0` 和程序路径，无需输入 PIN，也不会操作当前窗口。

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $url = 'https://github.com/wind127/windows-app-lock/releases/download/v2.1.0'
    $name = 'WindowGuard-v2.1.0-OneClick.zip'
    $dir = (New-Item -ItemType Directory -Path '.\WindowGuard-v2.1.0').FullName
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

### 用两个无敏感内容的窗口试一次

按 **Ctrl + Alt + Q** 或单击托盘图标，两个窗口应同时隐藏并上锁，不弹验证框。再触发一次，点 **取消**，确认窗口保持隐藏。再次触发，输入一次正确的 PIN 并点 **解锁全部**，两个窗口应一起恢复。

双击托盘图标打开设置，右键打开菜单。**触发记录** 可查看验证结果，**收起到托盘** 后保护继续生效，点 **退出** 才会结束运行。

## 哪些操作会触发验证？

| 操作 | 预期行为 |
| --- | --- |
| 还有应用未上锁时按快捷键或单击托盘图标 | 隐藏受保护的窗口，锁定保护列表中的全部应用。也可点 **立即上锁**。 |
| 再按一次、再次单击或点 **解锁全部** | 即使只想使用一个应用，输入一次正确的 PIN 也会解锁**所有已上锁的应用**。程序只恢复自己收起的窗口，不会启动已退出的程序。 |
| 唤回任一已上锁的应用 | 主窗口重新显示时会弹出 PIN 验证框，验证成功后全部解锁。未出现窗口时，可在主界面点 **解锁全部**。 |
| 取消或输错 PIN | 所有已上锁的应用保持锁定。连续输错 3 次会暂停验证 15 秒。 |
| 退出并重新打开应用 | 解锁后退出并重开应用，所有应用仍保持解锁，直到你再次统一上锁。上锁期间重开仍需验证 PIN。 |
| 锁定期间 Edge 多出窗口 | 优先恢复原窗口。若同一 Edge 进程仍有原窗口可恢复，新出现的窗口会最小化到任务栏，所有标签页均保留。 |

## 本机数据和使用边界

**触发记录** 只在最近 30 个本地自然日内的最新 200 条记录中筛选。**全部** 包含上锁、窗口唤回等事件。选择 **成功**、**失败** 或 **已取消** 可以单独查看相应的验证结果。要查看完整记录，点 **打开日志目录**。每日文件保存在 `data/history/guard-history-YYYY-MM-DD.jsonl`，旧文件继续保留。

首次启动时，若本地没有 `data/config.json`，且电脑上已有原版 Window Guard 配置，独立版会复制原版的应用列表和 PIN 验证信息。之后两份配置彼此独立。

日志不记录 PIN、窗口标题、截图或输入内容。**整个 `data/` 目录都是私有数据**，其中 `config.json` 包含 PIN 验证信息和程序路径。请勿随问题反馈或分发包上传。

本工具适合短暂离席防窥。窗口可能短暂闪现，应用自行弹窗也可能被记为唤回，记录无法确认操作者身份。管理员权限的窗口可能无法隐藏。具备本机权限的人可以结束程序或修改文件。处理机密内容时，请用 **Win + L** 锁屏。

## 部署选项与排错

左下角 **全局快捷键** 菜单可选 **Ctrl + Alt + Q**（默认）、**Ctrl + Q**、**Ctrl + Shift + F11** 或关闭。若与其他程序冲突，请改用其他组合键。部分应用会在收到 **Ctrl + Q** 时直接退出。关闭快捷键后仍可使用托盘图标。

### 检查已安装的程序

在 `WindowGuard.exe` 所在目录打开 PowerShell，运行 `.\Deploy.cmd --check`，再运行 `$LASTEXITCODE` 查看退出码。便携包的启动器只使用本地文件，当前会话已有实例时不会重复启动。外层一键脚本会检查已部署的程序文件，发现内容变化或文件缺失时，请换新目录解压。

### 从旧版升级

先用 ZoneDeck 或其他窗口管理工具恢复它们隐藏的窗口，再退出这些工具。解锁应用后，从托盘菜单正常退出旧版 Window Guard。旧版运行时，独立版会拒绝启动。

解压完整便携包，或在一键部署包目录运行 `.\Deploy.cmd --check`，先准备好新目录。备份旧版完整的 `data/` 目录。在新目录首次启动独立版前，将备份复制到新版 `WindowGuard.exe` 旁边，即可保留 PIN、应用列表、快捷键、语言偏好和触发记录。请使用新版自带的 `_internal`。启动器不会自动卸载旧程序。请改用新版启动器，避免旧快捷方式同时启动 ZoneDeck。

## 从源码运行

准备包含 `standalone_guard.py` 的源码目录，以及带 Tk 的 64 位 Python 3.11–3.12。在源码目录打开 PowerShell，运行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r versions.txt
.\.venv\Scripts\python.exe standalone_guard.py --check
$LASTEXITCODE
```

预期退出码为 `0`。如需从源码启动界面，运行 `.\.venv\Scripts\pythonw.exe standalone_guard.py`。

## 构建与测试

先安装[源码依赖](#从源码运行)，再在源码目录使用 PowerShell 7 执行以下命令。

```powershell
.\build.ps1 -Python .\.venv\Scripts\python.exe
.\build\dist\WindowGuard\Deploy.cmd --check
$LASTEXITCODE
```

构建脚本会运行单元测试、独立非输入桌面上的界面测试和打包自检。默认输出为 `build\dist\WindowGuard\WindowGuard.exe`。重复构建时请使用新的 `-BuildRoot` 并相应修改自检路径。

## 项目来源

本项目基于 Giorgos Xanthopoulos（Gexos）的 [Window Guard v0.6.1](https://github.com/Gexos/window-guard/tree/v0.6.1)，保留原模块、图标和 [MIT 许可](LICENSE)。独立版支持全局快捷键、托盘操作、一次验证解锁全部和本地触发记录。另见[第三方组件说明](THIRD_PARTY.md)。
