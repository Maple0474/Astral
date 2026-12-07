# -*- coding: utf-8 -*-
"""Simplified Chinese (zh-CN) message catalog."""
from __future__ import annotations

DEFAULT_HELP = (
    "1. 首次使用：点「获取离线信息」自动探测游戏安装路径并写入配置；探测不到时点「选择游戏路径」，"
    "在弹出的系统窗口里选中游戏根目录（包含 bin 子目录的那一层，选错层级会自动纠正）。\n"
    "2. 登录二选一：「扫码登录」用手机 STOVE App 扫右侧二维码；「账号密码登录」输入 STOVE 账号密码，"
    "若弹出验证码窗口，按提示在图上点选或旋转后提交。\n"
    "3. 点「启动游戏」一键完成静默续期、令牌兑换、管道服务与游戏拉起；运行期间按钮显示「游戏运行中」，"
    "关闭游戏后自动恢复。「停止」只中止当前任务，不影响已运行的游戏。\n"
    "4. 「续期」用于凭据静默续期，需要已有本地凭据；「清空离线信息」删除本地凭据并恢复到分发初始状态。\n"
    "5. state.json 内含登录凭据，等同账号密码，切勿上传。界面日志为明文（含凭据），"
    "「导出日志」导出的反馈日志已脱敏，可直接发送。\n"
    "6. 代理在状态栏右下角「网络」里切换：直连 / 跟随系统代理 / 手动指定，保存后即时生效；"
    "只管辖启动器自身的出站请求，不含游戏进程流量。\n"
    "7. 界面语言：点顶栏语言按钮可在中文与英文之间即时切换，设置会自动保存到 config.json。\n"
    "8. 本作品仅供个人学习研究，禁止任何形式的商用；使用产生的一切法律纠纷与责任由使用者自行承担。"
)

MESSAGES: dict[str, str] = {
    # ---------------- 应用标题 / 顶栏 ----------------
    "app.window_title": "ChaosZeroNightmareLauncher-Lite 卡厄思梦境极简启动器",
    "app.subtitle": "Chaos Zero Nightmare · 第三方极简启动器",
    "nav.help": "使用说明",
    "nav.lang_tooltip": "切换界面语言 / Switch language",
    "nav.tray": "托盘",

    # ---------------- 按钮通用 ----------------
    "btn.launch": "启动游戏",
    "btn.game_running": "游戏运行中",
    "btn.stop": "停止",
    "btn.renew": "续期",
    "btn.collect_offline": "获取离线信息",
    "btn.clear_offline": "清空离线信息",
    "btn.qr_login": "扫码登录",
    "btn.pwd_login": "账号密码登录",
    "btn.choose_path": "选择游戏路径",
    "btn.export_log": "导出日志",
    "btn.cancel": "取消",
    "btn.ok": "确定",
    "btn.login": "登录",
    "btn.reset": "重来",
    "btn.submit": "提交",
    "btn.save": "保存",
    "btn.close": "关闭",
    "btn.quit": "退出",
    "btn.minimize": "最小化",
    "btn.hide": "隐藏",

    # ---------------- 主界面面板 ----------------
    "panel.log_title": "运行日志",
    "panel.show": "显示",
    "panel.qr_title": "扫码登录",
    "panel.qr_placeholder": "登录二维码\n显示在这里",
    "panel.qr_click_hint": "点击二维码打开本地 png",
    "panel.path_unset": "未配置（获取离线信息 / 选择游戏路径）",
    "panel.exe_found": "✓ {exe} 存在",
    "panel.exe_missing": "✗ {exe} 缺失",
    "panel.net_placeholder": "网络: —",
    "panel.net_label": "网络: {target}",
    "panel.net_failed": "网络: 解析失败",

    # ---------------- 通用状态词 ----------------
    "word.found": "存在",
    "word.missing": "缺失",
    "word.still_missing": "仍缺失",
    "word.found_mark": "存在 ✓",
    "word.missing_mark": "缺失 ✗",
    "word.yes": "有",
    "word.no": "无",
    "word.direct": "直连",
    "word.qr_expired": "已过期",
    "word.qr_closed": "已关闭",

    # ---------------- 状态栏 ----------------
    "status.ready": "状态: 就绪",
    "status.running": "状态: 运行中…",
    "status.stop_requested": "状态: 已请求停止",
    "status.renewing": "状态: 静默续期中…",
    "status.renewed": "状态: 已续期",
    "status.no_creds": "状态: 无凭据, 请扫码登录",
    "status.renew_failed": "状态: 续期失败, 请扫码登录",
    "status.requesting_qr": "状态: 申请二维码…",
    "status.waiting_qr": "状态: 等待手机扫码…",
    "status.logged_in_qr": "状态: 已登录 (扫码)",
    "status.logging_in_pwd": "状态: 账号密码登录中…",
    "status.waiting_captcha": "状态: 等待验证码…",
    "status.captcha_missing": "状态: 验证码模块缺失",
    "status.captcha_failed": "状态: 验证码未通过",
    "status.login_failed": "状态: 登录失败",
    "status.logged_in_pwd": "状态: 已登录 (账密)",
    "status.cancelled": "状态: 已取消",
    "status.game_already_running": "状态: 游戏已在大厅/运行中",
    "status.exe_missing": "状态: {exe} 缺失",
    "status.exchanging_token": "状态: 兑换游戏级 token…",
    "status.starting_pipe": "状态: 开启管道服务…",
    "status.launching_game": "状态: 拉起游戏…",
    "status.game_running_pipe": "状态: 游戏运行中 (管道保活中)",
    "status.launch_failed": "状态: 启动失败",
    "status.collecting_offline": "状态: 采集离线信息 (零联网)…",
    "status.game_dir_not_found": "状态: 未找到游戏目录",
    "status.offline_saved": "状态: 离线信息已写入 json (零联网)",
    "status.clearing_offline": "状态: 清空离线信息…",
    "status.reset_done": "状态: 已恢复初始状态",
    "status.path_set": "状态: 游戏路径已设定",
    "status.tray_enabled": "状态: 托盘模式已启用",
    "status.tray_disabled": "状态: 已关闭托盘模式",
    "status.tray_restored": "状态: 已从托盘恢复",
    "status.github_opened": "状态: 已打开 GitHub",
    "status.github_unconfigured": "状态: GitHub 地址未配置",
    "status.log_exported": "状态: 已导出反馈日志",
    "status.export_failed": "状态: 导出失败",
    "status.task_failed": "状态: 任务失败",
    "status.task_error": "状态: 任务异常",
    "status.lang_switched": "状态: 语言已切换",

    # ---------------- 对话框 ----------------
    "dlg.cred.email": "STOVE 账号（邮箱）",
    "dlg.cred.password": "密码",
    "dlg.captcha.title": "验证码 — {kind}（第 {step}/{total} 步）",
    "dlg.captcha.kind_click": "点选图案",
    "dlg.captcha.kind_rotate": "旋转对齐",
    "dlg.captcha.tip_click": (
        "在左侧场景图里，按从左向右的顺序依次点击所有与右侧「目标形状」相同的图案"
        "（可点多个，但不要多选和漏选，请注意顺序；点错了按「重来」）"
    ),
    "dlg.captcha.tip_rotate": (
        "拖动下方滑杆（或直接在图上按住左右拖动），把中间圆图转到与背景对齐；对齐后点「提交」"
    ),
    "dlg.captcha.clicked_count": "已点 {count} 个（点错了按「重来」）",
    "dlg.captcha.angle_value": "当前角度 {angle}°",
    "dlg.captcha.target_shape": "目标形状",
    "dlg.captcha.angle_label": "角度",
    "dlg.captcha.drag_hint": "也可以直接在左侧图上按住拖动旋转",
    "dlg.captcha.need_one_point": "至少点选一个位置",

    "dlg.net.title": "网络设置",
    "dlg.net.route_heading": "网络路径",
    "dlg.net.mode_direct": "直连（默认；显式锁定，忽略系统代理与环境变量）",
    "dlg.net.mode_system": "跟随系统代理（WinINET / PAC / WPAD）",
    "dlg.net.mode_manual": "手动指定代理",
    "dlg.net.proxy_url": "代理地址（手动模式，如 http://127.0.0.1:7890 / socks5://127.0.0.1:1080）",
    "dlg.net.bypass": "绕过表（分号分隔，支持 * 通配；留空表示不绕过）",
    "dlg.net.username": "用户名",
    "dlg.net.password": "密码",
    "dlg.net.auth_note": "代理账号/密码（可选，仅手动模式；明文存于 config.json）",

    "dlg.reset.body": (
        "将删除本地凭据(state.json)与运行时产物, 恢复到分发初始状态。\n"
        "下次启动需重新扫码登录。确定继续?"
    ),
    "dlg.picker.game_dir": "选择游戏安装目录（包含 bin 子目录的那一层）",

    "dlg.tray.enable_title": "启用托盘模式",
    "dlg.tray.enable_body": (
        "启用后：\n"
        "· 点窗口关闭按钮不再退出，而是先询问是否隐藏到托盘\n"
        "· 隐藏后程序继续在后台运行，游戏会话不会中断\n"
        "· 要真正退出：右键托盘图标 → 退出\n\n"
        "确定启用托盘模式吗？"
    ),
    "dlg.tray.balloon_enabled": "托盘模式已启用 —— 关闭窗口将先询问",
    "dlg.tray.minimize_title": "最小化到任务栏",
    "dlg.tray.minimize_body": (
        "将把窗口最小化到任务栏，程序继续在后台运行。\n"
        "正在执行的任务与游戏会话不会中断。\n\n"
        "也可以直接点「退出」关闭启动器。"
    ),
    "dlg.tray.hide_title": "隐藏到托盘",
    "dlg.tray.hide_body": (
        "将把窗口隐藏到托盘，程序继续在后台运行。\n"
        "正在执行的任务与游戏会话不会中断。\n\n"
        "要真正退出：右键托盘图标 → 退出。\n\n"
        "确定隐藏到托盘吗？"
    ),

    "help.default": DEFAULT_HELP,
    "help.unconfigured": (
        "使用说明待配置。\n\n"
        "在 config.json 的 \"gui\": {{ \"help_text\": \"...\" }} 里填入\n"
        "纯文本内容(支持多行), 保存后重新打开本窗口即可。"
    ),

    # ---------------- 托盘 (tray_flet.py) ----------------
    "tray.init_timeout": "托盘窗口初始化超时",
    "tray.menu_show": "显示窗口",
    "tray.menu_quit": "退出",

    # ---------------- GUI 运行日志 ----------------
    "gui.font_missing_cfg": "gui.font_file 不存在：{path}",
    "gui.log.ready": "[*] czn-lite GUI 就绪 (Flet)",
    "gui.log.cfg_builtin_only": "(仅内置默认值)",
    "gui.log.cfg_note": "[!] 配置: {note}",
    "gui.log.ui_font": "[dbg] 界面字体: {font}",
    "gui.log.no_cjk_font": (
        "[!] 未找到可用的中文字体，中文可能显示为方块/缺字；"
        "可安装 Noto Sans CJK，或把字体文件放到 assets/fonts/ 下"
    ),
    "gui.log.install_root_unset": "未配置 —— 点『获取离线信息』自动探测或点『选择游戏路径』手动指定",
    "gui.log.state_hint": "[dbg] state.json : {path} (凭据 + 设备信息; 删除它 = 退出登录)",
    "gui.log.launch_tip": "[dbg] 提示: 启动游戏 = 静默续期/扫码 → 兑换384 → 管道 → 拉起, 一键全流程",
    "gui.log.ui_error": "[x] 界面异常: {err}",
    "gui.log.pump_error": "[x] 内部泵异常（已恢复）：{err}",
    "gui.log.pipe_session_start": "[+] 检测到游戏管道会话 —— 游戏运行中",
    "gui.log.pipe_session_end": "[*] 游戏管道会话结束",
    "gui.log.route_resolve_err": "[!] 网络路径解析失败：{err}",
    "gui.log.route_changed": "[*] 网络路径变化: {label}（{source}）",
    "gui.log.route_info": "[*] 网络路径: {source} → {detail}",
    "gui.log.dialog_open_err": "[!] 对话框打开失败（可能已有一个在开）：{err}",
    "gui.log.captcha_decode_err": "[x] 验证码图片解码失败: {err}",
    "gui.log.captcha_no_scene": "[x] 缺少场景图 m_url，无法显示",
    "gui.log.captcha_unknown_type": "[x] 未知验证码类型：{kind}",
    "gui.log.manual_proxy_empty": "[!] 手动模式需要填代理地址 —— 已按直连处理",
    "gui.log.net_saved": "[*] 网络设置已保存并即时生效",
    "gui.log.github_unconfigured": "[!] GitHub 地址未配置 —— config.json → gui.github_url",
    "gui.log.github_open": "[*] 打开 GitHub: {url}",
    "gui.log.task_busy": "[!] 已有任务在运行, 请先停止",
    "gui.log.task_assert_err": "[x] 任务断言失败: {err}",
    "gui.log.task_error": "[x] 任务异常：{err}",
    "gui.log.stop_requested": "[*] 已请求停止 (已拉起的游戏进程不受影响)",
    "gui.log.state_read_err": "[dbg]   state.json 读取失败: {err}",
    "gui.log.precond_header": "[*] 前置条件检查:",
    "gui.log.precond_root_unset": "未配置(先获取离线信息)",
    "gui.log.preflight": "[{mark}] 网络预检: {detail}",
    "gui.log.renew_no_creds": "[x] 无本地凭据 —— 续期无从谈起, 请点『扫码登录』完成首次登录",
    "gui.log.renew_ok_saved": "[+] 静默续期成功 (新凭据已写回 state.json)",
    "gui.log.renew_expired": (
        "[x] 续期失败 —— 凭据已失效(官方启动器在别处登录过 / 放置过久)。"
        "请点『扫码登录』重新登录"
    ),
    "gui.log.qr_intro": "[*] 扫码登录: 全新登录, 不依赖本地凭据 (凭据失效时也用它)",
    "gui.log.qr_scan_prompt": "[*] 请用手机 STOVE App 扫码 (二维码已在右侧显示)",
    "gui.log.qr_regenerating": "[-] 二维码{reason} — 重新生成",
    "gui.log.qr_cancelled": "[*] 扫码已取消",
    "gui.log.qr_ok": "[+] 扫码登录成功 member_no={member_no} guid={guid}(启动器级) nickname={nickname}",
    "gui.log.pwd_intro": "[*] 账号密码登录（provider_cd=SO）",
    "gui.log.cancelled": "[*] 已取消",
    "gui.log.login_failed": "[x] 登录失败 code={code} msg={msg}",
    "gui.log.captcha_required": "[!] 服务端要求验证码（49700）—— 弹出验证码窗口",
    "gui.log.captcha_unavailable": "[x] 验证码模块不可用: {err}",
    "gui.log.captcha_not_passed": "[x] 验证码未通过",
    "gui.log.captcha_got_token": "[*] 拿到验证码 token（{length} 字符），重试登录…",
    "gui.log.captcha_still_failed": "[x] 带验证码仍失败 code={code} msg={msg}",
    "gui.log.captcha_token_invalid": "    code=49703 = 验证码 token 无效",
    "gui.log.captcha_token_rejected": "    ⇒ token 未被接受：可能头名不对，或已过期/被消费",
    "gui.log.pwd_ok": "[+] 账号密码登录成功 member_no={member_no} guid={guid}(启动器级) nickname={nickname}",
    "gui.log.creds_saved": "[dbg] 凭据已写回 state.json",
    "gui.log.game_session_active": "[!] 游戏会话进行中 —— 请先关闭游戏或点停止",
    "gui.log.game_exe_missing": (
        "[x] 游戏安装路径/{exe} 缺失 —— 请先点『获取离线信息』探测, "
        "点『选择游戏路径』手动指定, 或改 config.json → game.install_root"
    ),
    "gui.log.silent_renew_ok": "[+] 静默续期成功",
    "gui.log.login_ok": "[+] 登录成功 member_no={member_no} guid={guid}(启动器级) nickname={nickname}",
    "gui.log.exchange_failed_warn": "[!] 兑换失败 — 继续, 游戏后端极可能 41002",
    "gui.log.ri_check_ok": "[*] REQUIRED_INFO 自检通过 ({count} 字段) access len={length}",
    "gui.log.cancelled_pipe_kept": "[*] 已取消 (管道保持监听)",
    "gui.log.game_launched": "[+] 游戏已拉起 (直接启动主程序)",
    "gui.log.launch_criterion": (
        "[dbg] 成功判据: %LOCALAPPDATA%\\STOVEPCSDK3\\logs\\"
        "STOVE_CHAOSZERO\\BaseSDK_*.log 出现 Base_SetGameProfileCpp"
    ),
    "gui.log.launch_failed": "[x] 启动失败",
    "gui.log.offline_written": "[+] 离线信息已写入 json: {path}",
    "gui.log.game_dir_locate_failed": (
        "[x] 未能定位游戏目录 —— 请点『选择游戏路径』手动指定，"
        "或手动修改 config.json 的 game.install_root（填包含 bin 子目录的那一层）"
    ),
    "gui.log.install_root_detected": "[*] 检测到安装路径: {root} —— 写入 config.json",
    "gui.log.install_root_applied": "[+] 已写入并即时生效 ({exe} {state})",
    "gui.log.config_write_err": "[x] 写入 config.json 失败：{err}",
    "gui.log.reset_root_cleared": "{path} (game.install_root → 空)",
    "gui.log.reset_files_removed": "[+] 已清除 {count} 个本地文件, 恢复到分发初始状态:",
    "gui.log.reset_next_hint": (
        "[*] 下次启动将进入首次登录流程 (QR); "
        "install_root 已置空, 用『获取离线信息』重新探测安装路径"
    ),
    "gui.log.export_err": "[x] 导出反馈日志失败：{err}",
    "gui.log.export_ok": "[+] 反馈日志已导出（已脱敏，可直接发送）: {path}",
    "gui.log.export_plain_note": "[dbg] 界面日志为明文（含凭据），外发请用上面这个文件",
    "gui.log.video_missing": "[!] 启动动画素材缺失（assets/videos/*.mp4），跳过",
    "gui.log.no_video_assets": "无启动动画素材",
    "gui.log.video_unavailable": "[!] 启动动画不可用：{err}",
    "gui.log.video_play_err": "[!] 启动动画播放失败：{err}",
    "gui.log.qr_read_err": "[!] QR 读取失败: {err}",
    "gui.log.qr_open_local": "[*] 打开本地二维码: {path}",
    "gui.log.qr_none_local": "[dbg] 本地暂无 qr.png (面板空白)",
    "gui.log.qr_generated": "[+] 二维码已生成: {path} ({size} bytes)",
    "gui.log.qr_unlink_err": "[!] 二维码文件未能删除(可能被看图软件占用, 关掉它再试): {path} ({err})",
    "gui.log.choose_path_prompt": "[*] 选择游戏路径: 请在弹出的窗口中选择游戏安装目录（包含 bin 子目录的那一层）",
    "gui.log.picker_open_err": "[x] 打开目录选择窗口失败：{err}",
    "gui.log.choose_path_cancelled": "[*] 已取消选择游戏路径",
    "gui.log.choose_path_exe_warn": (
        "[!] 该目录下未找到 {exe}（{detail}）—— 仍将写入配置；"
        "请确认选的是包含 bin 子目录的那一层"
    ),
    "gui.log.choose_path_ok": "[+] 游戏路径已设定: {root} ({exe} {state})",
    "gui.log.tray_enable_err": "[x] 托盘启用失败：{err}",
    "gui.log.tray_enabled": "[*] 托盘模式已启用：关闭窗口将先询问，再决定是否隐藏",
    "gui.log.tray_icon_err": "[!] 托盘图标注册失败（Shell_NotifyIcon 返回失败），系统托盘里不会出现图标",
    "gui.log.tray_wine_warn": "[!] Wine/Proton 下托盘图标依赖 Wine 的系统托盘桥接，KDE Plasma 等桌面上常常看不到图标",
    "gui.log.tray_minimize_mode": "[*] 关闭窗口时将最小化到任务栏而不是隐藏，避免窗口找不回来（config.json → gui.tray_hide_mode）",
    "gui.log.tray_disabled": "[*] 托盘模式已关闭：关闭窗口将直接退出",
    "gui.log.minimized_to_taskbar": "[*] 已最小化到任务栏 —— 程序仍在后台运行，游戏会话保持",
    "gui.log.hidden_to_tray": "[*] 已隐藏到托盘 —— 程序仍在后台运行，游戏会话保持",
    "gui.log.lang_switched_en": "[*] 界面语言已切换为英文",
    "gui.log.lang_switched_zh": "[*] 界面语言已切换为中文",

    # ---------------- 阶段标识 ----------------
    "stage.startup": "启动",
    "stage.silent_renew": "静默续期",
    "stage.qr_login": "扫码登录",
    "stage.pwd_login": "账号密码登录",
    "stage.launch_game": "启动游戏",
    "stage.collect_offline": "获取离线信息",
    "stage.token_renew": "令牌续期",
    "stage.token_exchange": "兑换游戏级令牌",

    # ---------------- captcha.py ----------------
    "captcha.not_base64": "<非 base64>",
    "captcha.no_key": "[captcha] keys 无 captcha_key: {data}",
    "captcha.round_failed": "[captcha] 第 {attempt} 轮未通过，重来",
    "captcha.step_info": "[captcha] 题型={kind}  第 {step}/{total} 步",
    "captcha.answer_err": "[captcha] 作答异常: {err!r}",
    "captcha.user_cancelled": "[captcha] 用户放弃",
    "captcha.submitting": "[captcha] 提交答案（解码后: {decoded}）",
    "captcha.got_token": "[captcha] 拿到 token（{length} 字符）",
    "captcha.code0_no_token": "[captcha] code=0 但无 token: {data}",
    "captcha.more_steps": "[captcha] 还有下一步，继续",
    "captcha.wrong_answer": "[captcha] 答错了，重新出题",
    "captcha.unexpected_resp": "[captcha] 未预期返回: {data}",
    "captcha.builtin_ui_err": "[captcha] 无法加载内置窗口（{err}），请自行提供 ui_ask",
    "captcha.selftest_encode": "=== 答案编码自检 ===",
    "captcha.selftest_decode": "=== 解码验证 ===",

    # ---------------- czn_lite.py：配置解析 ----------------
    "cfg.decoded_as": "配置以 {enc} 编码解码",
    "cfg.fixed_backslash": "已自动修复：路径键里的单反斜杠按字面处理",
    "cfg.backslash_still_err": "路径键规范化后仍失败：{err}",
    "cfg.strict_parse_err": "严格解析失败：{err}",
    "cfg.fixed_trailing_comma": "已自动修复：去掉多余的尾逗号",
    "cfg.comma_still_err": "去尾逗号后仍失败：{err}",
    "cfg.fixed_both": "已自动修复：单反斜杠 + 多余的尾逗号",
    "cfg.both_still_err": "路径键规范化+去尾逗号后仍失败：{err}",
    "cfg.fixed_escape": "已自动修复：非法转义序列",
    "cfg.generic_still_err": "通用修复后仍失败：{err}",
    "cfg.fallback_defaults": "配置无法解析，已退化为内置默认值",
    "cfg.not_json_object": "配置顶层不是 JSON 对象，已忽略",
    "cfg.not_found": "未找到 config.json：{path}",
    "cfg.read_err": "读取 config.json 异常：{err!r}",

    # ---------------- czn_lite.py：网络路径 ----------------
    "net.winhttp_unavail": "winhttp 不可用",
    "net.winhttp_open_err": "WinHttpOpen 失败",
    "net.no_autoproxy": "无可用的自动代理配置",
    "net.get_proxy_err": "WinHttpGetProxyForUrl 失败(err={code})",
    "net.eval_ok": "按 URL 求值成功",
    "net.pac_wpad_direct": "PAC/WPAD 判定直连",
    "net.eval_err": "求值异常 {err}",
    "net.src.system": "系统代理",
    "net.src.wininet": "系统(WinINET)",
    "net.src.pac": "系统(PAC)",
    "net.src.wpad": "系统(WPAD)",
    "net.src.override": "按域名覆盖",
    "net.src.manual": "手动代理",
    "net.src.default_direct": "默认直连",
    "net.dtl.sys_disabled": "配置里关掉了系统代理读取 → 直连",
    "net.dtl.sys_unreadable": "读不到系统代理配置 → 直连",
    "net.dtl.pac_failed": "PAC 求值失败（{note}）→ 直连",
    "net.dtl.pac_direct": "PAC 判定直连",
    "net.dtl.wpad_direct": "WPAD 判定直连",
    "net.dtl.sys_not_enabled": "系统未启用代理 → 直连",
    "net.dtl.sys_bypass": "命中系统绕过表 → 直连",
    "net.dtl.host_direct": "{host} → 直连",
    "net.dtl.manual_empty": "network.manual_url 为空 → 直连",
    "net.dtl.manual_bypass": "命中 manual_bypass → 直连",
    "net.dtl.sys_changed": "系统代理判定变化: {old} → {new}",
    "net.preflight_ok": "预检通过（{target}，{ms}ms）",
    "net.preflight_err": "预检失败（{target}）：{err}",
    "net.summary_err": "网络：解析失败（{err}）",
    "net.summary_ok": "网络：{target}（{source}）",

    # ---------------- czn_lite.py：会话与反馈日志 ----------------
    "report.session_header": "CZN Launcher Lite 会话日志（已脱敏）\n",
    "report.session_meta": "启动 {time} | 版本 {version} | 脱敏 {redaction}\n",
    "report.unspecified": "(未标注)",
    "report.redact_off": "关（明文）",
    "report.redact_on": "开",
    "report.disabled": "(未启用)",
    "report.none": "(无)",
    "report.read_failed": "(读取失败)",
    "report.not_set": "(未设置)",
    "report.title": "CZN Launcher Lite 反馈日志",
    "report.generated_at": "生成时间 : {time}",
    "report.version": "版本     : {version}",
    "report.executable": "可执行   : {exe}",
    "report.frozen": "冻结运行 : {frozen}",
    "report.redaction": "脱敏状态 : {state}",
    "report.state_unredacted": "★ 未脱敏（含明文凭据，切勿外发）",
    "report.state_redacted": "已脱敏，可直接发送",
    "report.note": (
        "说明     : 本文件按字段级规则脱敏：令牌/密码只保留长度，"
        "邮箱保留首字母与域名，member_no/guid 保留后几位，会话类 ID 保留前 8 位。"
    ),
    "report.section_env": "---- 环境快照 ----",
    "report.section_events": "---- 事件流 ----",

    # ---------------- czn_lite.py：安装路径与探测 ----------------
    "path.stripped_quotes": "去掉首尾空白/引号：{raw!r} -> {cleaned!r}",
    "path.slash_converted": "正斜杠已转为反斜杠",
    "path.up_from_exe": "指向了 exe 文件，上跳两级取游戏根",
    "path.up_from_bin": "指向了 bin 目录，上跳一级取游戏根",
    "path.normpath": "normpath：{before!r} -> {after!r}",
    "path.empty_root": "install_root 为空",
    "path.not_windows": "非 Windows 环境",
    "path.reg_read_err": "注册表 {sub} 读取失败：{err}",
    "path.reg_empty": "注册表 GamePath 为空",
    "path.reg_source": "注册表 {sub}\\GamePath",
    "path.reg_no_exe": "注册表 GamePath={gp!r} 下未找到游戏主程序（{detail}）",
    "path.detect_all_failed": "全部失败 —— 需在 config.json 里设置 game.install_root",
    "path.trace_reg": "注册表: {note}",
    "path.trace_drives": "可用盘符: {drives}",
    "path.trace_target": "探测目标: {target}",
    "path.trace_err": "异常 {pat} -> {err!r}",
    "path.trace_hit": "命中 {pat} -> {found}",
    "path.trace_no_match": "探测模式全部未命中（共 {patterns} 条 × {drives} 盘符）",

    # ---------------- czn_lite.py：凭据 / 注册表 / 认证 ----------------
    "auth.migrated_legacy": "[+] 已迁移旧凭据：{src} -> {dst}",
    "auth.migrate_err": "[!] 旧凭据迁移失败（不影响启动）：{err}",
    "auth.caller_generated": "[*] 全新环境：已生成并写入 CallerDetail 安装指纹",
    "auth.caller_write_err": "[!] CallerDetail 写注册表失败（本次请求仍携带生成值）：{err}",
    "auth.caller_rotated": "[*] CallerDetail 已轮换（自愈重试）",
    "auth.caller_rotate_err": "[!] CallerDetail 轮换写注册表失败：{err}",
    "auth.machine_guid_err": "[!] 读取 MachineGuid 失败：{err}",
    "auth.imported_guid": "[+] 已从官方启动器日志导入 guid：{guid}",
    "auth.pine_key_err": "PINE key 必须是 16 字节（32 hex）",
    "auth.non_json_resp": "[{tag}] 非 JSON 响应 {status}: {body}",
    "auth.image_captcha_req": "[!] 服务端要求图片验证码",
    "auth.captcha_3_fails": "[signin] 验证码三次未通过",
    "auth.captcha_no_url": "[captcha] 服务端未返回验证码图片地址，验证码流程不可用；请使用扫码登录",
    "auth.captcha_saved": "[+] 验证码图片已保存：{path}（{size} 字节）",
    "auth.captcha_input_prompt": "验证码图片已打开，输入图中字符：",
    "auth.captcha_no_token": "[captcha] 校验响应中没有 token: {data}",
    "auth.captcha_cleaned": "[*] 临时验证码图片已清理：{path}",
    "auth.no_rt_skip": "[!] 没有可用的 refresh_token，跳过续期",
    "auth.renew_failed": "[!] 续期失败 code={code} msg={msg}",
    "auth.renew_44010": "[!] 44010 表示该 refresh_token 已失效（官方启动器在别处登录过同一账号，或凭据放置过久），请重新扫码登录",
    "auth.renew_ok": "[+] 续期成功：member_no={member_no} user_id={user_id}",
    "auth.gc_tid_dbg": "[dbg][gc/check] Transaction-ID = device_key = {tid}（会话级同值）",
    "auth.launcher_token_len": "[+] 启动器级令牌长度 {length}（仅此级别可通过 gc/check 鉴权）",
    "auth.game_token_ok": "[+] 游戏级令牌兑换成功，长度 {length}",
    "auth.gc_no_token": "[!] gc/v1.4/check 未返回令牌（HTTP {status}；401=鉴权失败，400000=令牌级别不符），回退启动器级令牌",
    "auth.gc_err_fallback": "[!] gc/v1.4/check 异常，回退启动器级令牌：{err}",
    "auth.no_rt_for_game": "[!] 没有 refresh_token，无法兑换游戏级令牌",
    "auth.refresh_failed": "[!] 刷新失败 code={code} msg={msg}",
    "auth.fallback_refresh_ok": "[+] 兜底刷新成功：member_no={member_no} user_id={user_id}",
    "auth.game_token_applied": "[+] 游戏级令牌已应用：guid={guid} member_no={member_no}",
    "auth.guid_unresolved": "[!] 未能确定 guid，游戏登录极可能报 41002；可在 state.json 中写入 \"guid\": \"...\" 显式指定",
    "auth.no_official_ri": "[!] 官方日志中没有 REQUIRED_INFO 明文，reg_dt/birth_dt 可能缺失（41002 风险）",
    "auth.filled_from_official": "[+] 已从官方日志补齐账号字段：{fields}",
    "auth.silent_renew_err": "[!] 静默续期失败：{err}",

    # ---------------- czn_lite.py：管道与游戏拉起 ----------------
    "pipe.listening": "[pipesrv] 监听 {pipe}",
    "pipe.unknown_pkt": "[pipesrv] 忽略未知包 {packet}",
    "pipe.session_err": "[pipesrv] 会话异常：{err}",
    "pipe.game_exited_log": "[pipesrv] 游戏进程 {pid} 已退出，取消挂起读取以结束会话",
    "pipe.game_exited_ev": "游戏进程退出，结束管道会话",
    "pipe.got_1000": "[pipesrv] 收到 1000 握手（{size} 字节）",
    "pipe.1000_content": "[dbg][pipesrv] 1000 内容：{text}",
    "pipe.no_pubkey": "[pipesrv] 1000 中没有 publicKey：{keys}",
    "pipe.pubkey_ok": "[pipesrv] 公钥已接收（{length} 字符）",
    "pipe.handshake_done": "[pipesrv] 握手完成（2000/2001 已推送）",

    "launch.cannot_launch": "[x] 无法拉起：游戏目录未配置或 {exe} 不存在",
    "launch.expected_exe": "    期望 {exe} = {detail}",
    "launch.dir_exists": "    该目录存在   = {exists}",
    "launch.bin_exists": "    其下 bin     = {exists}",
    "launch.set_root_hint": "    提示：请在 config.json 里设置 game.install_root（填包含 bin 子目录的那一层）。",
    "launch.shellexec_ok": "[launch] 游戏进程已创建（ShellExecuteExW，句柄 {handle}）",
    "launch.shellexec_err": "[!] ShellExecuteExW 失败（Win32 错误码 {code}），回退 CreateProcessW 直启",
    "launch.shellexec_timeout": "[!] ShellExecuteExW {seconds} 秒未返回（可能被残留进程或隐藏对话框阻塞）",
    "launch.already_running": "[+] 检测到 {exe} 已在运行，视为已拉起",
    "launch.createproc_ok": "[launch] 游戏进程已创建（CreateProcessW，pid={pid}）",
    "launch.failed_detail": "[x] 拉起失败：{err}（file={file} dir={dir}）",
    "launch.diag_stdout": "[launch] 诊断模式：stdout/stderr → {path}",
    "launch.main_pid": "[launch] 主程序 pid={pid}",
    "launch.no_game_token_warn": "[!] 缺少游戏级令牌，回退启动器级（游戏后端将报 41002）",
    "ri.missing_field": "[REQUIRED_INFO] 缺少必填字段 {key}",
    "ri.not_numeric": "[REQUIRED_INFO] {key} 必须是数字字符串，实际 {value}",
    "ri.unknown_field": "[!] REQUIRED_INFO 含未知字段 {key}（协议表中不存在）",

    # ---------------- czn_lite.py：自检与命令行 ----------------
    "cli.dryrun_banner": "=== DRY RUN：管道握手 + 环境变量组装验证 ===",
    "cli.dryrun_env_ok": "[+] 环境变量组装 OK（{count} 个变量，令牌来自游戏级）",
    "cli.dryrun_mguid_err": "读取 MachineGuid 失败",
    "cli.not_windows": "<非 Windows>",
    "cli.dryrun_ri_ok": "[+] REQUIRED_INFO 校验 OK（{count} 字段，游戏级令牌）",
    "cli.dryrun_aes_err": "aesKey 须不少于 32 字符",
    "cli.dryrun_pipe_ok": "[+] 管道握手自测 OK（1000→2000→2001，1001 只收不应答）",
    "cli.dryrun_shellexec": "[+] ShellExecute 参数：file={file} dir={dir}（主程序无参数）",
    "cli.dryrun_exe_exists": "[+] {exe} 存在：{exists}",
    "cli.desc": "czn-lite 控制台版（与 GUI 共用同一套核心逻辑）",
    "cli.arg_keepalive": "只运行管道保活服务（配合已运行的游戏）",
    "cli.arg_dryrun": "自检：验证管道握手与环境变量组装，不登录不联网",
    "cli.arg_offline": "不联网：仅用 state.json 构建诊断数据，绝不轮换凭据",
    "cli.arg_nolaunch": "完成登录与兑换后停止，不拉起游戏",
    "cli.arg_guid": "显式指定 REQUIRED_INFO 的 guid（默认自动导入）",
    "cli.arg_capture": "诊断：重定向游戏进程 stdout 到文件",
    "cli.arg_lang": "界面语言（默认读取 config.json → gui.language）",
    "cli.offline_mode": "[*] --offline：仅用 state.json 构建诊断数据，不联网",
    "cli.no_creds_qr": "[*] 无有效凭据，进入二维码扫码登录（手机 STOVE App）",
    "cli.qr_saved": "[+] 二维码已保存：{path}（{size} 字节）",
    "cli.qr_url": "[+] 扫码地址：{url}",
    "cli.qr_regenerating": "[-] 二维码{reason}，重新生成",
    "cli.qr_cleaned": "[*] 临时二维码已清理：{path}",
    "cli.login_ok": "[+] 登录成功 member_no={member_no} guid={guid}（启动器级）nickname={nickname}",
    "cli.exchanging_token": "[*] 兑换游戏级令牌：signin(RT) → gc/v1.4/check…",
    "cli.exchange_failed": "[!] 兑换失败，游戏后端极可能报 41002",
    "cli.ri_ok": "[*] REQUIRED_INFO 自检通过（{count} 字段）",
    "cli.ri_summary": "    guid={guid} member_no={member_no} provider_cd={provider_cd} 令牌长度={length}",
    "cli.env_ok": "[*] 环境变量已组装（{count} 个）",
    "cli.keepalive_offline_err": "[!] --keepalive-only 需要真实令牌，不能与 --offline 同用",
    "cli.keepalive_only": "[*] --keepalive-only：只运行管道保活服务（不拉起游戏）",
    "cli.pipe_keepalive_wait": "[*] 管道保活中，Ctrl+C 退出",
    "cli.exit": "\n[*] 退出",
    "cli.stop_before_launch": "[*] --offline/--no-launch：停在启动前",
    "cli.launching_in_3s": "[*] 3 秒后拉起游戏…",
    "cli.game_launched": "[+] 游戏已拉起（直接启动主程序）",
    "cli.launch_failed": "[-] 拉起失败",
    "cli.main_keepalive_wait": "[*] 主进程保活中，Ctrl+C 退出（游戏可继续运行）",
}
