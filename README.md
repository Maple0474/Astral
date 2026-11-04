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
python gui_flet.py     # 图形界面（Flet / Material 3）
python czn_lite.py     # 控制台版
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
| `game.install_root` | 游戏安装目录；用「获取离线信息」自动探测，或用「选择游戏路径」手动指定 |
| `game.game_exe` | 游戏主程序相对路径（默认 `bin\ssr-stove-shield.exe`），启动与路径检测都以它为目标；游戏版本改名时改这一项 |
| `platform.caller_id` | 官方客户端版本串 |

`state.json` 由程序自动生成，内含登录凭据，**等同账号密码，切勿外传**。

> 手动选择游戏路径时，选**包含 `bin` 子目录的那一层**。选错层级（指到
> `bin` 或某个 exe）启动器会自动上跳纠正，并在日志里写明。

## 网络与代理

默认**直连**（显式锁定，不受系统代理与 `http_proxy` 等环境变量影响）。需要时点状态栏右侧「网络」切换，或改 `config.json` 的 `network.mode`：

| 值 | 说明 |
|---|---|
| `direct` | 直连（默认） |
| `system` | 跟随系统代理（支持静态代理、PAC、WPAD） |
| `manual` | 手动指定，如 `socks5://127.0.0.1:1080` |

覆盖范围：**启动器的全部出站请求**都走这一条路 —— 登录 / 令牌兑换、扫码轮询、
验证码素材与提交。已实测核验：把 `network.mode` 设成指向死端口的手动代理后，
上述每一类请求都改走该代理（`ConnectionError … over proxy 127.0.0.1:9`）。
**不含**游戏进程自己的流量 —— 那是游戏引擎的 curl，需要代理请用系统代理/TUN。

## 日志与反馈

界面日志**明文**（含凭据，请勿直接外发）；「导出日志」导出的是**已脱敏**的反馈日志，可直接发送。

## 界面语言 / Language

界面支持中文与英文，顶栏「English / 中文」按钮即时切换并写回 `config.json` 的
`gui.language`（`auto` = 跟随系统语言，`zh`，`en`）。控制台版可用 `--lang en`。

## Linux（Wine / Proton）下中文缺字

Wine/Proton 里没有「微软雅黑」，旧版界面会出现「启.游.」这类缺字。现在启动器会自动
寻找可用的中文字体并注册给界面，查找顺序：

1. `config.json` → `gui.font_file`（手动指定字体文件路径）
2. 程序目录下 `assets/fonts/` 里的任意 `.ttf` / `.otf` / `.ttc`
3. Windows 字体目录、以及经 `Z:` 盘访问的 Linux 系统字体
   （`/usr/share/fonts`、`~/.local/share/fonts`、Steam 容器的 `/run/host/fonts` 等）

日志开头的 `[dbg] 界面字体:` 一行会显示实际用到的字体。若系统里没有中文字体，
安装一个即可（如 `sudo apt install fonts-noto-cjk` / `sudo pacman -S noto-fonts-cjk`），
或把字体文件直接放进 `assets/fonts/`。

### 托盘

Wine/Proton 下托盘图标依赖 Wine 的系统托盘桥接，KDE Plasma（尤其 Wayland）上常常看不到。
因此 `gui.tray_hide_mode` 默认 `auto`：Wine/Proton 下关闭窗口改为**最小化到任务栏**，
原生 Windows 下仍隐藏到托盘。可显式设为 `hide` 或 `minimize`。关闭窗口的询问框里也有「退出」按钮。

`gui.tray_enabled` 为 `true` 时启动即直接启用托盘，不再弹确认框；界面上的托盘开关会自动写回此项。

### 任务栏图标模糊（Lutris）

Flet 只给窗口 32×32 的图标，Wine 原样交给 Linux 桌面，放大后就糊了。程序目录里的
`linux_desktop_icon.py` 可以自动修正（在 Linux 里用系统 python3 运行，**不要**经 Wine）：

```
python3 linux_desktop_icon.py
```

它会找到可执行文件在本目录的 Lutris 游戏，在其配置里加环境变量 `GAMEID=umu-cznlite`
（原文件备份为 `.bak`），使窗口类名变为 `steam_app_cznlite`；再安装 256 px 图标和对应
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
top bar to switch instantly; the choice is saved to `config.json` → `gui.language`
(`auto` follows the system UI language — under Wine/Proton that is your `LANG`;
`zh`; `en`). The console version accepts `--lang en`.

### Quick start

1. Keep `config.json` next to the exe and run `czn-lite-flet.exe`
   (from source: `pip install -r requirements.txt`, then `python gui_flet.py`).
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

1. `config.json` → `gui.font_file` (explicit path to a font file)
2. any `.ttf` / `.otf` / `.ttc` in `assets/fonts/` next to the program
3. the Windows fonts folder, and Linux system fonts through the `Z:` drive
   (`/usr/share/fonts`, `~/.local/share/fonts`, Steam's `/run/host/fonts`, …)

The `[dbg] UI font:` line at the top of the log shows which font was picked. If you have
no CJK font installed, install one (e.g. `sudo apt install fonts-noto-cjk`,
`sudo pacman -S noto-fonts-cjk`) or drop a font file into `assets/fonts/`.

### System tray under Wine / Proton

Under Wine/Proton the tray icon depends on Wine's system tray bridge, which often does not
show up in KDE Plasma's tray (especially on Wayland, or with Proton's Wayland driver).
Hiding the window would then leave the launcher running with no way back, so
`gui.tray_hide_mode` defaults to `auto`: under Wine/Proton closing the window **minimizes
it to the taskbar** instead, while native Windows still hides it to the tray. Set it to
`hide` or `minimize` to force either behaviour. The close dialog also has a **Quit** button.

With `gui.tray_enabled: true` the tray is turned on at startup without a confirmation prompt;
flipping the **Tray** switch in the UI saves this setting for you.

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
installs a 256 px icon and a hidden `.desktop` file with the matching `StartupWMClass`.
Restart the launcher from Lutris afterwards. `--dry-run` only previews the changes,
`--remove` deletes the desktop file and icon, and `--wm-class <class>` skips Lutris and
uses the class you give it (see `xprop WM_CLASS`).

### Building

On Windows run `build_flet.bat`. From Linux (or anywhere), let GitHub build it: the
workflow in `.github/workflows/build-windows.yml` runs on every push, pull request, or
manual trigger (Actions tab → *Build Windows package* → *Run workflow*) and uploads
`czn-lite-flet-<commit>-windows-x64.zip` under the run's **Artifacts**. Pushing a tag such
as `v0.2.0` also publishes the zip as a GitHub Release.
