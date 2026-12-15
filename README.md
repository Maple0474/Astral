# CZN Launcher Lite

Chaos Zero Nightmare（卡厄思梦境）国际服第三方极简启动器.

> **免责声明**：本项目为非官方第三方工具，与 Smilegate / STOVE 无任何关联。
> 仅供个人学习研究，禁止商业用途。使用本项目可能违反游戏服务条款并带来账号风险，
> 一切后果由使用者自行承担。

## 快速开始

**使用打包版**

1. 解压后确认 `config.json` 与 exe 位于同一目录
2. 运行 `czn-lite-flet.exe`
3. 点「获取离线信息」自动探测游戏安装路径，探测不到可点「选择游戏路径」手动指定
4. 点「扫码登录」，用手机 STOVE App 扫码,已支持账号密码登录，输入账号密码登录并完成验证码（stove要求验证码，第三方启动器只做转发和ui交互优化）后效果等同扫码登录
5. 点「启动游戏」

**从源码运行**

```bash
pip install -r requirements.txt
python main.py         # 图形界面（Flet / Material 3）
python main.py --cli   # 控制台版
```

## 目录结构

```text
CZN-Launcher-Lite/
├── main.py              # 唯一入口：初始化路径/配置/i18n，拉起 Flet UI
├── core/                # 公共底层（paths / config / i18n / events / platform_utils）
├── launcher/            # 登录、验证码、游戏路径探测与进程拉起
├── modloader/           # 模组加载器后端（预留）
├── ui/                  # Flet 界面（app / tray / views / components）
├── mods/                # 内置模组目录（预留，打包时整目录打入）
├── locales/             # 多语言文本（zh_CN / en_US）
├── assets/              # 图标与启动动画
└── tests/               # 单元测试
```

## 两种登录方式

| 方式 | 说明 |
|---|---|
| **扫码登录** | 用手机 STOVE App 扫码。**推荐**，无需输入账号密码 |
| **账号密码登录** | 在启动器内输入 STOVE 账号密码。首次通常会要求做人机验证码 |

### 关于账号密码登录

STOVE 的账密登录在服务端会要求**交互式人机验证码**（点选形状 / 旋转对齐），
启动器会弹出一个窗口让你作答。这类验证码**无法自动识别**（属于 CV 任务），
必须人工点一下。

## 环境要求

- Windows 10/11 x64
- 已安装游戏本体
- 源码运行需要 Python 3.12

## 配置

全部配置集中在 `config.json`。所有配置信息和账号信息本地明文保存。

| 键 | 说明 |
|---|---|
| `launcher.game.install_root` | 游戏安装目录；用「获取离线信息」自动探测，或用「选择游戏路径」手动指定 |
| `launcher.game.game_exe` | 游戏主程序相对路径（默认 `bin\ssr-stove-shield.exe`），启动与路径检测都以它为目标；游戏版本改名时改这一项 |
| `launcher.platform.caller_id` | 官方客户端版本串 |

`state.json` 由程序自动生成，内含登录凭据，**等同账号密码，切勿外传**。

> 手动选择游戏路径时，选**包含 `bin` 子目录的那一层**。选错层级（指到
> `bin` 或某个 exe）启动器会自动上跳纠正，并在日志里写明。

## 日志与反馈

界面日志**明文**（含凭据，请勿直接外发）；「导出日志」导出的是**已脱敏**的反馈日志，可直接发送。

## 界面语言 / Language

界面支持中文与英文，顶栏「English / 中文」按钮即时切换并写回 `config.json` 的
`ui.language`（`auto` = 跟随系统语言，`zh`，`en`）。控制台版可用 `python main.py --cli --lang en`。

## Linux（Wine / Proton）下中文缺字

Wine/Proton 里没有「微软雅黑」，旧版界面会出现「启.游.」这类缺字。现在启动器会自动
寻找可用的中文字体并注册给界面，查找顺序：

1. `config.json` → `ui.font_file`（手动指定字体文件路径）
2. 程序目录下 `assets/fonts/` 里的任意 `.ttf` / `.otf` / `.ttc`
3. Windows 字体目录、以及经 `Z:` 盘访问的 Linux 系统字体
   （`/usr/share/fonts`、`~/.local/share/fonts`、Steam 容器的 `/run/host/fonts` 等）

日志开头的 `[dbg] 界面字体:` 一行会显示实际用到的字体。若系统里没有中文字体，
安装一个即可（如 `sudo apt install fonts-noto-cjk` / `sudo pacman -S noto-fonts-cjk`），
或把字体文件直接放进 `assets/fonts/`。

### 托盘

启用托盘模式后，关闭窗口会先询问是否隐藏到托盘（隐藏后程序继续在后台运行，游戏会话保持；要真正退出可右键托盘图标 → 退出，或直接在询问框点击「退出」）。

`ui.tray_enabled` 为 `true` 时启动即直接启用托盘，不再弹确认框；界面上的托盘开关会自动写回此项。
Wine/Proton 下托盘图标依赖 Wine 的系统托盘桥接，KDE Plasma（尤其 Wayland）上可能看不到图标，请确认系统托盘桥接正常后再启用。

### 任务栏图标模糊（Lutris）

Flet 只给窗口 32×32 的图标，Wine 原样交给 Linux 桌面，放大后就糊了。程序目录里的
`linux_desktop_icon.py` 可以自动修正（在 Linux 里用系统 python3 运行，**不要**经 Wine）：

```
python3 linux_desktop_icon.py
```

它会找到可执行文件在本目录的 Lutris 游戏，在其配置里加环境变量 `GAMEID=umu-cznlite`
（原文件备份为 `.bak`），使窗口类名变为 `steam_app_cznlite`；再安装 512 px 图标和对应
`StartupWMClass` 的隐藏 `.desktop` 文件。之后从 Lutris 重启启动器即可。
`--dry-run` 只预览，`--remove` 撤销桌面文件与图标，`--wm-class <类名>` 可跳过 Lutris 手动指定。

## 构建

```
双击运行 build_flet.bat
```

也可以不在 Windows 上构建：仓库自带 GitHub Actions（`.github/workflows/build-windows.yml`），
每次推送都会在 Windows 机器上打包，成品 zip 在 Actions 页面对应运行的 Artifacts 里下载；
推送 `v*` 标签（如 `v0.2.0`）时还会自动发布到 Releases。

## 许可

GNU General Public License v3.0，见 [LICENSE](LICENSE)。assets 目录内素材遵循各自独立协议，不属于本项目作者所有


---

## English

Third-party minimal launcher for the global (STOVE) version of Chaos Zero Nightmare.

> **Disclaimer**: unofficial tool, not affiliated with Smilegate / STOVE. For personal
> study only, no commercial use. Using it may violate the game's terms of service and
> put your account at risk — you use it at your own risk.

### Language

The UI is available in Chinese and English. Use the **中文 / English** button in the
top bar to switch instantly; the choice is saved to `config.json` → `ui.language`
(`auto` follows the system UI language — under Wine/Proton that is your `LANG`;
`zh`; `en`). The console version accepts `python main.py --cli --lang en`.

### Quick start

1. Keep `config.json` next to the exe and run `czn-lite-flet.exe`
   (from source: `pip install -r requirements.txt`, then `python main.py`).
2. Click **Collect offline info** to auto-detect the game install path, or
   **Choose game path** to pick it manually (the folder that contains `bin`).
3. Log in with **QR login** (scan with the STOVE mobile app, recommended) or
   **Password login** (a captcha window may pop up — solve it by hand).
4. Click **Launch game**.

`state.json` is created automatically and holds your login credentials — treat it like
your password. The on-screen log is plain text; **Export log** writes a redacted copy
that is safe to share.

### Linux (Wine / Proton): missing Chinese glyphs

Wine/Proton has no "Microsoft YaHei", which made Chinese text render with missing
characters (e.g. "启动游戏" showing as "启.游."). The launcher now looks for a CJK font
and registers it with the UI, in this order:

1. `config.json` → `ui.font_file` (explicit path to a font file)
2. any `.ttf` / `.otf` / `.ttc` in `assets/fonts/` next to the program
3. the Windows fonts folder, and Linux system fonts through the `Z:` drive
   (`/usr/share/fonts`, `~/.local/share/fonts`, Steam's `/run/host/fonts`, …)

The `[dbg] UI font:` line at the top of the log shows which font was picked. If you have
no CJK font installed, install one (e.g. `sudo apt install fonts-noto-cjk`,
`sudo pacman -S noto-fonts-cjk`) or drop a font file into `assets/fonts/`.

### System tray

When tray mode is enabled, closing the window asks whether to hide it to the tray
(the launcher keeps running in the background and the game session is preserved;
right-click the tray icon → **Quit** or click **Quit** in the close dialog to exit).

With `ui.tray_enabled: true` the tray is turned on at startup without a confirmation prompt;
flipping the **Tray** switch in the UI saves this setting for you.
Under Wine/Proton, the tray icon relies on Wine's system tray bridge and may not appear
on desktops such as KDE Plasma (especially on Wayland).

### Blurry taskbar icon under Lutris

Flet gives its window only a 32×32 icon, and Wine passes exactly that to the Linux
desktop, which then scales it up. `linux_desktop_icon.py` (in the program folder, next to
`assets/`) fixes this. Run it on Linux with the system `python3`, **not** through Wine:

```
python3 linux_desktop_icon.py
```

It finds the Lutris game whose executable is in that folder and adds the environment
variable `GAMEID=umu-cznlite` to its config (the original is kept as `.bak`). That changes
the window class from the shared `steam_app_default` to `steam_app_cznlite`. It then
installs a 512 px icon and a hidden `.desktop` file with the matching `StartupWMClass`.
Restart the launcher from Lutris afterwards. `--dry-run` only previews the changes,
`--remove` deletes the desktop file and icon, and `--wm-class <class>` skips Lutris and
uses the class you give it (see `xprop WM_CLASS`).

### Building

On Windows run `build_flet.bat`. From Linux (or anywhere), let GitHub build it: the
workflow in `.github/workflows/build-windows.yml` runs on every push, pull request, or
manual trigger (Actions tab → *Build Windows package* → *Run workflow*) and uploads
`czn-lite-flet-<commit>-windows-x64.zip` under the run's **Artifacts**. Pushing a tag such
as `v0.2.0` also publishes the zip as a GitHub Release.
