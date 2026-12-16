# 织梦 · Astral

简体中文 | [English](README_EN.md)

轻量级第三方 STOVE PC 客户端启动器与一体化模组加载器，支持 Windows 及 Linux（Wine / Proton）。

> **免责声明**：本项目为非官方第三方开源工具，与 Smilegate / STOVE 无任何关联。
> 仅供个人学习研究，禁止任何形式的商业用途。使用本项目可能违反目标服务条款并带来账号风险，
> 一切后果由使用者自行承担。
>
> **本项目免费开源。若你是付费购买的，请立即申请退款并向平台举报商家。**

## 特性

- **暗色界面**：基于 Flet（Material 3），包含启动主页 / 模组 / 日志 / 设置四栏。
- **三种登录方式**：手机 STOVE App 扫码登录、浏览器 Google OAuth 登录、账号密码登录（含交互式验证码）。
- **一键启动**：自动完成续期、令牌兑换、命名管道保活与 UAC 提权；支持 Safecut 直启与 ucldr 引导两种模式。
- **一体化 ModLoader**：自动检测并备份原版主程序，扫描 `mods/` 动态合成 `modloader.js`，支持模组选项与一键还原纯净 exe。
- **内置模组**：SpeedMod & 繁转简（默认启用）、SkinRender、SkinUnlocker（Beta）。
- **其他**：中英文切换、系统托盘、脱敏日志导出、Wine / Proton 适配。

## 快速开始

### 打包版

1. 从 [Releases](https://github.com/Maple0474/Astral/releases) 下载 zip，解压后进入 `Astral` 目录
2. 运行 `Astral.exe`
3. 点「获取离线信息」自动探测游戏路径；失败时点「选择游戏路径」，选中包含 `bin` 子目录的那一层
4. 完成登录
5. 在「模组」页按需调整，点「启动游戏」

登录凭据保存在 `state.json`，等同账号密码，请勿外传。

### 源码运行

```bash
pip install -r requirements.txt
python main.py
```

## 内置模组

| 模组 | 作者 | 默认 | 说明 |
|---|---|---|---|
| **SpeedMod & 繁转简** (`speedmod`) | 9S | 启用 | 全局加速、跳过动画、本地繁转简与日志导出 |
| **SkinRender** (`skinrender`) | 夜瞳 / 如果那时 | 关闭 | 皮肤渲染与异画卡面，不改资源包与账号数据 |
| **SkinUnlocker** (`skinunlocker`) | Astral | 关闭 | 本地皮肤解锁（Beta）；启用时请关闭 SkinRender |

也可以把含 `mod.json` 的模组文件夹或单文件 `.js` 放入 `mods/` 目录，然后在「模组」页刷新列表。

## 模组加载器与启动模式

- **ModLoader 总开关**：开启后启动前按 `mods/` 中的启用状态与顺序合成 `bin\modloader.js`；关闭则以无 JS 模组方式启动。
- **引导模式**：默认 Safecut 直启（跳过 `ucldr`，启动前自动应用 Safecut 补丁）；也可切换为通过官方 `ucldr` 引导器拉起。
- **还原纯净 exe**：首次修改自动保存 `.orig` 备份；在「设置」中可随时恢复原始主程序并清理 `modloader.js`。

## 环境要求

- Windows 10/11 x64（或 Linux + Wine / Proton）
- 已安装游戏本体
- 源码运行需要 Python 3.12

## 构建与发布

- 本地运行 `build_flet.bat` 打包，输出至 `dist\Astral\Astral.exe`（需要 `vendor\flet-windows.zip`，版本与校验值见脚本）。
- 推送 / PR / 手动触发时，GitHub Actions 自动构建 zip 并上传为 artifact。
- 推送 `v*` 标签时额外创建一个带 zip 的 Draft Release。

## 测试

```bash
python -m unittest discover -s tests -v
```

## 致谢与许可

- 本项目源自 **yporoc** 的开源项目（原仓库基于 GPL-3.0 发布，现已转为私有仓库）。
- 本项目基于 **GNU General Public License v3.0** 开源，详见 [LICENSE](LICENSE)。
- `assets/` 内素材与 `mods/` 内各模组遵循各自作者与协议，不属于启动器本体。
