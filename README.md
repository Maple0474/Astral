# 织梦 · Astral

轻量级第三方 STOVE PC 客户端极简启动器与一体化模组加载器（支持 Windows 及 Linux Wine / Proton）。

> **免责声明**：本项目为非官方第三方开源工具，与 Smilegate / STOVE 无任何关联。
> 仅供个人学习研究，禁止任何形式的商业用途。使用本项目可能违反目标服务条款并带来账号风险，
> 一切后果由使用者自行承担。

## 核心特性

- **现代沉浸式暗色界面**：基于 Flet (Material 3) 打造全屏 Hero 主页、启动动画背景与「启动主页 / 模组 / 日志 / 设置」四栏导航。
- **三种登录方式**：支持手机 STOVE App **扫码登录**（推荐）、浏览器 **Google OAuth 登录**，以及带交互式点选/旋转人机验证码弹窗的 **账号密码登录**。
- **双模式一键拉起**：自动串联静默续期、游戏级令牌兑换、命名管道保活与 UAC 提权，支持 **Safecut 直启**（默认跳过官方引导器弹窗）与 **ucldr 引导** 双模式切换。
- **一体化 ModLoader**：后台检测目标主程序修改状态与 `.orig` 原版备份；自动扫描 `mods/` 目录（支持含 `mod.json` 的模组包与单文件 `.js`），按依赖与优先级动态合成 `bin\modloader.js`（内置 `speedmod` 与 `skinrender`）；支持在「设置」中一键还原纯净原版主程序。
- **跨平台与安全辅助**：中英文界面实时切换、系统托盘后台保活、反馈日志字段级脱敏导出，以及 Linux（Wine / Proton）下自动中文字体匹配与 Lutris 任务栏图标修复脚本。

## 快速开始

**使用打包版**

1. 解压发布压缩包，进入 `Astral` 目录并确认 `config.json` 与 `Astral.exe` 位于同一目录
2. 运行 `Astral.exe`
3. 点「获取离线信息」自动探测本地游戏安装路径，探测不到可点「选择游戏路径」手动指定（包含 `bin` 子目录的那一层）
4. 使用「扫码登录」「Google 登录」或「账号密码登录」完成授权
5. 如需启用或调整模组，在「模组」页切换总开关、引导模式及各模组状态
6. 点「启动游戏」一键完成续期、补丁同步、管道服务与主程序拉起

启动动画会自动扫描 `assets/videos/` 下所有 `launch*` 视频（如 `launch1.mp4`、`launch2.mp4`、`launch_intro.webm`、`launch3.mkv`），无需改代码；支持的后缀以 `core/paths.py` 中的 `SUPPORTED_VIDEO_EXTS` 为准。运行日志仅在停留在底部时自动跟随新日志，向上翻看历史时不会被拉回底部，可点「跳到最新」返回。

**从源码运行**

```bash
pip install -r requirements.txt
python main.py         # 图形界面（Flet / Material 3）
python main.py --cli   # 控制台版
```

## 目录结构

```text
Astral/
├── main.py              # 唯一入口：初始化路径/配置/i18n，处理 UAC 提权并拉起 Flet UI
├── core/                # 公共底层（paths / config / i18n / events / platform_utils）
├── launcher/            # 登录（扫码 / Google / 账密）、验证码、路径探测与管道拉起
├── modloader/           # PE 补丁流水线（Toolkit + Safecut）、mods 解析与动态合成后端
├── ui/                  # Flet 界面（app / tray / views / components）
├── mods/                # 模组目录（打包时整目录打入，含 speedmod / skinrender）
├── locales/             # 多语言文本（zh_CN / en_US）
├── assets/              # 图标与启动动画
└── tests/               # 单元测试
```

## 登录方式说明

| 方式 | 说明 |
|---|---|
| **扫码登录** | 用手机 STOVE App 扫码。**推荐**，无需输入账号密码 |
| **Google 登录** | 唤起默认浏览器完成 Google OAuth 授权并回传凭据 |
| **账号密码登录** | 输入 STOVE 账号密码；若服务端要求（49700），弹出内置交互式人机验证码窗口 |

### 关于账号密码登录

STOVE 的账密登录在服务端通常会触发**交互式人机验证码**（点选图案 / 旋转对齐），
启动器会弹出内置作答窗口转发挑战与提交结果。此类验证码需人工点选或拖动完成。

## 模组加载器与启动模式

- **ModLoader 总开关（`modloader.enabled`）**：开启后，启动前按 `mods/` 中的启用状态与 `order` 顺序自动合成 `bin\modloader.js` 并同步主程序入口 Hook；关闭则以无 JS 模组状态启动。
- **引导模式（`modloader.use_ucldr`）**：
  - 关闭（默认，**Safecut 直启**）：启动前自动应用 Safecut 补丁，直接拉起主程序并跳过 `ucldr` 引导器。
  - 开启（**ucldr 模式**）：不叠加 Safecut，通过官方 `ucldr` 引导器拉起，仅在启用模组时注入 `modloader.js` 引导。
- **还原纯净 exe**：首次修改会自动保存 `.orig` 备份；在「设置」→「一键还原纯净 exe」可随时恢复原始主程序并清理 `bin\modloader.js`。

## 环境要求

- Windows 10/11 x64（或 Linux + Wine / Proton）
- 已安装对应客户端本体
- 源码运行需要 Python 3.12

## 配置

全部配置集中在 `config.json`（分为 `launcher`、`modloader`、`ui` 三段），本地凭据自动保存在 `state.json`（**等同账号密码，切勿外传**）。

| 键 | 说明 |
|---|---|
| `launcher.game.install_root` | 安装根目录；用「获取离线信息」自动探测，或用「选择游戏路径」手动指定 |
| `launcher.game.game_exe` | 目标主程序相对路径（默认 `bin\ssr-stove-shield.exe`），路径探测与启动均以它为目标 |
| `launcher.platform.caller_id` | 官方客户端版本串 |
| `modloader.enabled` | 是否启用 ModLoader 注入 |
| `modloader.use_ucldr` | 是否通过 `ucldr` 拉起（`false` 时自动启用 Safecut 直启） |
| `ui.language` | 界面语言（`auto` = 跟随系统，`zh`，`en`） |
| `ui.github_url` | 顶栏 GitHub 按钮跳转地址 |

> 手动选择路径时，选**包含 `bin` 子目录的那一层**。选错层级（指到 `bin` 或某个 exe）启动器会自动上跳纠正，并在日志里写明。

## 日志与反馈

「日志」页显示的运行日志为**明文**（含凭据，请勿直接外发）；「导出日志」导出的是**已脱敏**的反馈日志，可直接发送。

## 界面语言 / Language

界面支持中文（窗口标题「织梦 · Astral」）与英文（窗口标题「Astral」），顶栏 **English / 中文** 按钮即时切换并写回 `config.json` 的 `ui.language`。控制台版可用 `python main.py --cli --lang en`。

## Linux（Wine / Proton）下中文缺字

Wine/Proton 里没有「微软雅黑」，界面会出现缺字。启动器会自动寻找可用的中文字体并注册给界面，查找顺序：

1. `config.json` → `ui.font_file`（手动指定字体文件路径）
2. 程序目录下 `assets/fonts/` 里的任意 `.ttf` / `.otf` / `.ttc`
3. Windows 字体目录、以及经 `Z:` 盘访问的 Linux 系统字体
   （`/usr/share/fonts`、`~/.local/share/fonts`、Steam 容器的 `/run/host/fonts` 等）

日志开头的 `[dbg] 界面字体:` 一行会显示实际用到的字体。若系统里没有中文字体，安装一个即可（如 `sudo apt install fonts-noto-cjk` / `sudo pacman -S noto-fonts-cjk`），或把字体文件放进 `assets/fonts/`。

### 托盘

启用托盘模式后，关闭窗口会先询问是否隐藏到托盘（隐藏后程序继续在后台运行，管道会话保持；要真正退出可右键托盘图标 → 退出，或直接在询问框点击「退出」）。

`ui.tray_enabled` 为 `true` 时启动即直接启用托盘，界面上的托盘开关会自动写回此项。
Wine/Proton 下托盘图标依赖 Wine 的系统托盘桥接，KDE Plasma（尤其 Wayland）上可能看不到图标。

### 任务栏图标模糊（Lutris）

Flet 只给窗口 32×32 的图标，Wine 原样交给 Linux 桌面，放大后就糊了。程序目录里的 `linux_desktop_icon.py` 可以自动修正（在 Linux 里用系统 `python3` 运行，**不要**经 Wine）：

```bash
python3 linux_desktop_icon.py
```

它会找到可执行文件在本目录的 Lutris 条目，在其配置里加环境变量 `GAMEID=umu-cznlite`（原文件备份为 `.bak`），再安装 512 px 图标和对应 `StartupWMClass` 的隐藏 `.desktop` 文件。之后从 Lutris 重启启动器即可。
`--dry-run` 只预览，`--remove` 撤销桌面文件与图标，`--wm-class <类名>` 可跳过 Lutris 手动指定。

## 构建

```bat
双击运行 build_flet.bat
```

打包完成后输出至 `dist\Astral\Astral.exe`。也可以使用 GitHub Actions（`.github/workflows/build-windows.yml`），每次推送都会在 Windows Runner 上自动打包，成品 `Astral-<commit>-windows-x64.zip`（解压后顶层目录为 `Astral/`）可在 Actions 页面对应运行的 Artifacts 里下载；推送 `v*` 标签（如 `v0.2.0`）时还会自动发布到 Releases。

## 致谢与许可

- 本项目源自 **yporoc** 的开源项目（原仓库基于 GPL-3.0 协议发布，现已转为私有仓库）。
- 本项目基于 **GNU General Public License v3.0** 开源，详见 [LICENSE](LICENSE)。`assets/` 目录内素材及 `mods/` 内各独立模组遵循各自作者与独立协议，不属于启动器本体作者所有。

---

## English

Lightweight third-party minimal launcher and unified ModLoader for STOVE PC clients (Windows & Linux Wine/Proton).

> **Disclaimer**: Unofficial third-party open-source tool, not affiliated with Smilegate / STOVE.
> For personal study and research only; commercial use is prohibited. Using it may violate
> the target service's terms of service and put your account at risk — you use it at your own risk.

### Highlights

- **Full-bleed Dark Hero UI**: Built with Flet (Material 3), featuring launch video stage, bottom launch dock, and **Home / Mods / Logs / Settings** views.
- **Three Login Methods**: **QR login** (STOVE mobile app, recommended), browser **Google OAuth login**, and **Password login** with an interactive click/rotate captcha solver dialog.
- **Dual-Mode Launch Pipeline**: Handles silent token renewal, game-level token exchange, named-pipe keep-alive, and UAC elevation in one click, supporting **Safecut Direct** (default) and **ucldr** boot modes.
- **Unified ModLoader**: Inspects executable patch status in the background, keeps clean `.orig` backups, discovers and composes `mods/` packages (`mod.json` folders and standalone `.js` scripts) into `bin\modloader.js` (including `speedmod` and `skinrender`), and provides one-click **Restore clean exe** in Settings.
- **Cross-Platform Utilities**: Instant Chinese/English switching, system tray background keep-alive, redacted feedback log export, automatic CJK font lookup under Wine/Proton, and `linux_desktop_icon.py` for sharp Lutris taskbar icons.

### Quick Start

**Packaged Release**

1. Extract the archive into the `Astral` folder and verify `config.json` sits next to `Astral.exe`.
2. Run `Astral.exe`.
3. Click **Collect offline info** to auto-detect the install folder, or **Choose game path** to pick it manually (the folder that contains `bin`).
4. Sign in via **QR login**, **Google login**, or **Password login** (solve the interactive captcha if prompted).
5. Configure mods and boot mode in **Mods** if desired, then click **Launch game**.

**From Source**

```bash
pip install -r requirements.txt
python main.py         # GUI (Flet / Material 3)
python main.py --cli   # Console CLI
```

`state.json` is created automatically and holds your login credentials — treat it like your password. The **Logs** view displays plain text; **Export log** writes a redacted copy safe to share.

### Language

The UI supports Chinese (`织梦 · Astral`) and English (`Astral`). Use the **中文 / English** button in the top bar to switch instantly; the choice is saved to `config.json` → `ui.language` (`auto`, `zh`, `en`). The CLI version accepts `python main.py --cli --lang en`.

### Linux (Wine / Proton): Missing Chinese Glyphs & Tray

Wine/Proton lacks "Microsoft YaHei", so Astral automatically searches for a CJK font in this order:

1. `config.json` → `ui.font_file`
2. Any `.ttf` / `.otf` / `.ttc` in `assets/fonts/`
3. Windows fonts and Linux system fonts via `Z:` (`/usr/share/fonts`, `~/.local/share/fonts`, Steam `/run/host/fonts`, …)

When tray mode is enabled (`ui.tray_enabled`), closing the window hides to the system tray while keeping the pipe session alive. On Linux, `linux_desktop_icon.py` registers a 512 px icon and `StartupWMClass` for Lutris (`python3 linux_desktop_icon.py`, `--dry-run`, `--remove`, `--wm-class <class>`).

### Building

Run `build_flet.bat` on Windows to produce `dist\Astral\Astral.exe`, or use the GitHub Actions workflow in `.github/workflows/build-windows.yml`, which builds `Astral-<commit>-windows-x64.zip` (extracting to `Astral/`) on every push/PR/dispatch and attaches releases on `v*` tags.

### Credits & License

- Derived from **yporoc**'s project (originally released under GPL-3.0; upstream repository is now private).
- Licensed under **GNU General Public License v3.0** — see [LICENSE](LICENSE). Assets under `assets/` and individual mods under `mods/` remain subject to their respective licenses and authors.
