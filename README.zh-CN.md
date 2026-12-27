[English](README.md) · [简体中文](README.zh-CN.md)

# Window Guard · ZoneDeck 联动版

临时离开 Windows 电脑时，用 ZoneDeck 隐藏工作区，选定的应用会静默上锁。等窗口再次出现，才弹出 PIN 验证框。

| 1 · 隐藏后静默上锁 | 2 · 重新打开时验证 | 3 · 查看验证结果 |
| --- | --- | --- |
| [![演示程序仍在运行，已静默上锁](docs/demo/silent-lock.png)](docs/demo/silent-lock.png) | [![演示程序唤回时弹出 PIN 框](docs/demo/pin-prompt.png)](docs/demo/pin-prompt.png) | [![记录依次包含失败、取消和重试成功](docs/demo/activity.png)](docs/demo/activity.png) |

以上为 v1.2.0 简体中文浅色界面的真实截图，点击可放大。演示在隔离的 Windows 桌面上进行，使用测试数据并模拟 ZoneDeck 事件。

## 快速开始

```text
请按 https://github.com/wind127/window-guard-zonedeck 的快速开始在个人空目录校验并解压 v1.3.0 一键包，运行部署脚本自动检测 ZoneDeck，缺失时下载并校验便携版，未运行时启动，最后报告联动自检退出码和程序路径，无需询问我的 PIN。
```

在 **Windows 10 或 11 x64** 上使用系统自带的 Windows PowerShell 5.1。无需预装原版 Window Guard、ZoneDeck 或 Python，部署无需管理员权限或 PIN。

[v1.3.0](https://github.com/wind127/window-guard-zonedeck/releases/tag/v1.3.0) 发布后，以下下载链接生效。两个 ZIP 任选一个。

- [一键包（推荐）](https://github.com/wind127/window-guard-zonedeck/releases/download/v1.3.0/WindowGuardZD-1.3.0-OneClick.zip) 按需下载并校验完整包。
- [Windows x64 完整便携包](https://github.com/wind127/window-guard-zonedeck/releases/download/v1.3.0/WindowGuardZD-1.3.0-windows-x64.zip) 自带联动版程序和部署脚本。缺少 ZoneDeck 时仍需联网。

如需在解压前[手动校验压缩包](#手动校验压缩包)，请同时下载 [SHA256SUMS.txt](https://github.com/wind127/window-guard-zonedeck/releases/download/v1.3.0/SHA256SUMS.txt)。

1. 在文件资源管理器中右键点击 ZIP，选择 **全部提取**，解压到仅自己可写、未开启云同步的个人空目录。
2. 打开解压后的文件夹，双击 **`Deploy.cmd`**。已有源码时也可以在仓库根目录双击同名文件。脚本复用正在运行的 ZoneDeck，未运行时查找并启动，缺失时自动下载并校验便携版。首次启动可能弹出 ZoneDeck 设置引导。
3. **退出码 `0`** 表示托盘组件就绪且已连接 ZoneDeck。脚本显示 `WindowGuardZD.exe` 的路径，自检结束后由你决定何时开启保护。

**从 v1.2.0 等旧版升级时**，旧版可继续单独运行。部署脚本不会自动替换已有程序或覆盖配置。请在新空目录部署，自检通过后退出旧版，备份整个 `data/` 目录。首次启动新版前，将备份复制到新版 `WindowGuardZD.exe` 旁边，以保留 PIN、应用列表和触发记录。

**首次启用保护时**，在 ZoneDeck 中配置一个能正常隐藏的工作区。若原版 Window Guard 正在运行，请先退出，再双击 `WindowGuardZD.exe`。联动版会从已有的原版配置复制应用列表和 PIN 验证信息。没有原版配置时，列表为空，需要自己设置 PIN。

### 用无敏感内容的窗口试一次

1. 确认界面显示 **ZoneDeck 已连接**。若尚未设置 PIN，点 **设置 PIN**，输入 4 至 12 位数字。设置后按钮变为 **更改 PIN**。打开测试应用，在左侧选择 **保护应用**，点 **添加应用**，选中测试窗口。列表优先显示本机程序的图标，读取不到时使用内置的 Microsoft Fluent 图标。
2. 按配置好的 ZoneDeck 隐藏热键，或在已启用时双击鼠标中键。保护列表中的所有应用都会静默上锁，可查看 **已上锁** 的应用数量。也可以直接点 **立即静默上锁**。
3. 重新显示测试窗口，取消验证后，窗口应继续隐藏。再次打开并输入正确的 PIN，只有这个应用会解锁。输错时验证框会提示错误，连续输错 3 次会暂停验证 15 秒。
4. 从左侧导航或托盘打开 **触发记录**，查看时间、程序文件名、事件和结果。选 **失败** 可查找输错 PIN 的记录，选 **全部** 可回到完整列表。点 **收起到托盘** 后保护继续生效，点 **退出** 才会结束运行。

## 哪些操作会触发验证？

| 操作 | 预期行为 |
| --- | --- |
| 隐藏工作区 | 联动版从只读接口检测到 ZoneDeck 进入隐藏状态后，锁定保护列表里的全部应用，包括当前工作区以外的应用。 |
| 最小化窗口或切换工作区 | 只有 ZoneDeck 报告进入隐藏状态才会上锁。没有可隐藏窗口时，可以手动上锁。 |
| 恢复工作区 | 重新显示窗口的每个受限应用可能分别弹出验证框。ZoneDeck 自己设置的密码仍然有效。 |
| 再次启动已运行的应用 | 有主窗口重新显示时可以触发验证。没出现窗口时可点 **解锁所选应用**。由 ZoneDeck 收起的原窗口仍需通过 ZoneDeck 恢复。 |
| 退出曾经上锁的应用 | 所有匹配进程退出后重新上锁。后台进程可能延迟这一步。 |

## 本机数据和使用边界

**触发记录** 只在最近 30 个本地自然日内的最新 200 条记录中筛选。**全部** 包含上锁、窗口唤回等事件。选择 **成功**、**失败** 或 **已取消** 可以单独查看相应的验证结果。要查看完整记录，点 **打开日志目录**。每日文件保存在 `data/history/guard-history-YYYY-MM-DD.jsonl`，旧文件继续保留。

日志不记录 PIN、窗口标题、截图或输入内容。**整个 `data/` 目录都是私有数据**，其中 `config.json` 包含 PIN 验证信息和程序路径。请勿随问题反馈或分发包上传。

本工具适合短暂离席防窥。窗口可能短暂闪现，应用自行弹窗也可能被记为唤回，记录无法确认操作者身份。ZoneDeck 连接中断时已上锁的应用继续受保护，新的隐藏操作可能漏检。管理员权限的窗口可能无法隐藏。具备本机权限的人可以结束程序或修改文件。处理机密内容时，请用 **Win + L** 锁屏。

## 部署选项与排错

脚本在同目录和 `WindowGuardZD\` 中查找联动版。缺少时从 v1.3.0 发布页下载完整包和 `SHA256SUMS.txt`，按文件名匹配唯一一条校验记录，验证 ZIP 后再核对脚本内置的 `WindowGuardZD.exe` 和 `_internal\` 内容摘要。

脚本会检测已安装的 ZoneDeck 和常用便携位置，找不到时才下载 [ZoneDeck 4.0.0 便携版](https://github.com/IvanHanloth/ZoneDeck/releases/tag/v4.0.0)，校验 SHA-256 后解压到联动版程序旁的 `ZoneDeck\`。

若 ZoneDeck 正在运行但没有响应，脚本会重试连接，不会另开一个实例。自动查找时会跳过不完整或无法验证的副本。启动前会检查 `ZoneDeck.exe` 和 `config.exe`，支持官方 4.0.0 文件或同一发布者签名有效的 4.x 更新版。指定的路径无效或目标文件夹已被占用时，脚本会停止，不覆盖原有文件。

在脚本目录打开 PowerShell 可直接获取退出码。若 ZoneDeck 便携版放在其他目录且尚未运行，请在第一行末尾加上 `-ZoneDeckPath "$HOME\Apps\ZoneDeck\ZoneDeck.exe"`，换成实际路径。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\deploy.ps1
$LASTEXITCODE
```

| 退出码 | 含义与处理 |
| --- | --- |
| `0` | 自检通过。需要保护时启动 `WindowGuardZD.exe`。 |
| `1` | 部署失败。按提示检查目录权限、下载或校验结果。 |
| `2` | 缺少联动版资源。请保留完整的 `_internal` 目录。 |
| `3` | ZoneDeck 未响应。确认其已启动并完成首次设置，再重试。 |

### 仅运行只读自检

在 `WindowGuardZD.exe` 所在目录运行以下命令。自检不下载文件、不启动 ZoneDeck、不开窗口，也不读取用户配置。ZoneDeck 未运行时返回 `3`。

```powershell
(Start-Process .\WindowGuardZD.exe -ArgumentList "--check","--require-zone" -Wait -PassThru -WindowStyle Hidden).ExitCode
```

### 手动校验压缩包

将所选 ZIP 和 `SHA256SUMS.txt` 保存在同一目录，在该目录打开 PowerShell。下载完整包时将第一行的文件名改为 `WindowGuardZD-1.3.0-windows-x64.zip`。看到 `SHA-256 OK` 后再解压。联动版未签名，Windows 可能提示未知发布者。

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

## 从源码运行

准备 Git 和带 Tk 的 64 位 Python 3.10–3.12，在 PowerShell 运行以下命令。

```powershell
git clone https://github.com/wind127/window-guard-zonedeck.git
cd window-guard-zonedeck
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r versions.txt
.\.venv\Scripts\python.exe linked_guard.py --check --require-zone
$LASTEXITCODE
```

自检退出码与便携版相同。要启动界面，请运行 `.\.venv\Scripts\pythonw.exe linked_guard.py`。

## 构建与测试

装好上述源码依赖后，在 PowerShell 7 运行 `.\build.ps1 -Python .\.venv\Scripts\python.exe`。脚本依次运行单元测试、独立非输入桌面上的界面测试和打包自检。输出在 `build\dist\WindowGuardZD`，包含 `Deploy.cmd` 和 `deploy.ps1`。请将 `_internal` 与可执行文件放在一起。重复构建时请使用新的 `-BuildRoot`。联动版入口为 `linked_guard.py`。

## 项目来源

本项目基于 Giorgos Xanthopoulos（Gexos）的 [Window Guard v0.6.1](https://github.com/Gexos/window-guard/tree/v0.6.1)，保留原模块、图标和 [MIT 许可](LICENSE)。这个独立版本增加了 ZoneDeck 状态监听、静默上锁和本地触发记录。[ZoneDeck](https://github.com/IvanHanloth/ZoneDeck) 作为独立进程运行。另见[第三方组件说明](THIRD_PARTY.md)。
