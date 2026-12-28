# Third-party software · 第三方组件

Window Guard v2.0.1 runs as a standalone Windows app. The [MIT license](LICENSE) covers the application. Third-party components retain their own licenses. ZoneDeck was an external program in earlier releases. The v2.0.1 launcher retrieves only the matching Window Guard portable archive and verifies it against the SHA-256 in `portable.txt`.

Window Guard v2.0.1 在 Windows 上独立运行。应用采用 [MIT 许可](LICENSE)，第三方组件保留各自的许可证。旧版曾与外部程序 ZoneDeck 联动。v2.0.1 一键部署脚本只下载同版 Window Guard 便携包，按 `portable.txt` 中的 SHA-256 校验。

| Component / 组件 | Use / 用途 | Source and terms / 来源和许可 |
| --- | --- | --- |
| Window Guard 0.6.1 | Original `window_guard.py`, application and tray icons / 原始模块和图标 | [Gexos, MIT](https://github.com/Gexos/window-guard/tree/v0.6.1) |
| Microsoft Fluent UI System Icons (`@fluentui/svg-icons` 1.1.348) | Interface and fallback app icons / 界面图标和应用备用图标 | [Microsoft, MIT](https://github.com/microsoft/fluentui-system-icons/tree/953b27cf2619d09f10a700ab48f11f423140e1aa) · [npm](https://www.npmjs.com/package/@fluentui/svg-icons/v/1.1.348) |
| ZoneDeck 4.0.0 | Historical integration through v1.3.0 only / 仅用于 v1.3.0 及更早版本的联动 | [ZoneDeck, GPL-3.0](https://github.com/IvanHanloth/ZoneDeck/tree/v4.0.0) |
| pystray 0.19.5 | System tray / 托盘 | [Moses Palmér, LGPL-3.0-or-later](https://pypi.org/project/pystray/0.19.5/) |
| Pillow 12.3.0 | Reading icon files / 读取图标 | [Pillow, MIT-CMU and included notices](https://pypi.org/project/pillow/12.3.0/) |
| six 1.17.0 | pystray dependency / 托盘组件依赖 | [six, MIT](https://pypi.org/project/six/1.17.0/) |
| Python and Tcl/Tk | Runtime and desktop widgets / 运行时和窗口组件 | [Python license and notices](https://docs.python.org/3/license.html) · [Tcl/Tk](https://www.tcl-lang.org/software/tcltk/license.html) |
| PyInstaller 6.22.3 | Packaging and bootloader / 打包和引导程序 | [License and bootloader exception](https://pyinstaller.org/en/stable/license.html) |

## Microsoft Fluent UI System Icons · 微软 Fluent 系统图标

Copyright (c) 2020 Microsoft Corporation. The [MIT license](assets/fluent/LICENSE) and [source manifest](assets/fluent/manifest.json) accompany the icons in `assets/fluent/`. Each `assets/fluent/<key>.png` is a 96 × 96 transparent PNG rendered from a 24 px Regular SVG with `@resvg/resvg-js` 2.6.2. The manifest maps each key to its original SVG path and lists SHA-256 checksums for the SVG and PNG. The portable build includes these files under `_internal/assets/fluent/`.

源码目录 `assets/fluent/` 包含图标、[MIT 许可原文](assets/fluent/LICENSE)和[来源清单](assets/fluent/manifest.json)。每个 `assets/fluent/<key>.png` 均由 `@resvg/resvg-js` 2.6.2 将 24 像素常规版 SVG 渲染为 96 × 96 像素的透明 PNG。清单列出图标名称对应的原始 SVG 路径以及 SVG 和 PNG 的 SHA-256 校验值。便携版将这些文件放在 `_internal/assets/fluent/` 下。

## Portable release · 便携版

When distributing a Windows build, include the applicable license texts in `licenses/`, the matching application sources in `sources/application.zip` and the unmodified pure Python pystray wheel in `sources/`. Open the wheel as a ZIP to read or edit its Python sources. Include notices for the runtime used to build the package, such as [CPython 3.12.11 for Windows x64](https://github.com/astral-sh/python-build-standalone/releases/tag/20250818).

分发 Windows 便携包时，请在 `licenses/` 中附上相应许可原文，在 `sources/application.zip` 中提供对应的应用源码，并在 `sources/` 中附上未经改动的 pystray 纯 Python wheel。按 ZIP 格式打开 wheel 即可查看和修改源码。请附上构建所用运行时的许可声明，例如上方链接中的 CPython 3.12.11 x64 发行包。

## Rebuild with a different tray library

pystray is used unmodified. You may modify it, replace it with a compatible version and debug your changes. In a clean source checkout, create the virtual environment described in [Run from source](README.md#run-from-source). Replace the `pystray` directory under `.venv\Lib\site-packages` with your modified sources, then run `.\build.ps1 -Python .\.venv\Scripts\python.exe -BuildRoot .\build\custom`. The application source, build scripts and tests are in this repository. When redistributing a binary, include the relevant third-party notices and applicable source materials.

## 使用修改后的托盘库重新构建

项目使用未经改动的 pystray。你可以修改、替换和调试这个库。请先按[从源码运行](README.zh-CN.md#从源码运行)在干净的源码目录里建立虚拟环境，用修改后的源码替换 `.venv\Lib\site-packages` 下的 `pystray` 目录，再运行 `.\build.ps1 -Python .\.venv\Scripts\python.exe -BuildRoot .\build\custom`。仓库提供应用源码、构建脚本和测试。分发二进制时请附带相应的第三方声明和必要的源码。
