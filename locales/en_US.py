# -*- coding: utf-8 -*-
"""English (en-US) message catalog."""
from __future__ import annotations

DEFAULT_HELP = (
    "1. First run: open \"More\" → \"Collect offline info\" (or go to \"Settings\") "
    "to auto-detect the install path and save it to config.json. If nothing is found, "
    "click \"Choose game path\" (or the top path pill) and pick the root folder that "
    "contains the bin sub-folder (wrong nesting levels are corrected automatically).\n"
    "2. Three login methods: \"QR login\" — scan the QR overlay on the home screen "
    "with the STOVE mobile app (recommended); \"Google login\" — authorize in your "
    "default browser; \"Password login\" — enter your STOVE account and password, "
    "and solve the interactive click/rotate captcha window if prompted.\n"
    "3. Launch game: click \"Launch game\" to perform silent token renewal, token "
    "exchange, ModLoader/patch sync, pipe service startup, and launch in one go. "
    "While running the button shows \"Game running\" and resets once you exit. "
    "\"Stop\" only cancels the current launcher task and does not close an already "
    "running process.\n"
    "4. Mods & dual boot modes: open the \"Mods\" tab to inspect executable patch "
    "status, toggle ModLoader and individual mods (supports mod.json packages and "
    "standalone .js files under mods/), and switch between \"Safecut Direct\" "
    "(default, bypasses ucldr) and \"ucldr\" boot mode. Use \"Restore clean exe\" "
    "in \"Settings\" anytime to revert to the vanilla backup.\n"
    "5. Credentials & reset: \"Renew\" silently refreshes saved credentials; "
    "\"Clear offline info\" removes local credentials (state.json) and runtime "
    "artifacts to reset the launcher.\n"
    "6. Privacy & logs: state.json holds your login credentials — treat it like "
    "your password and never share it. The \"Logs\" tab shows plain text (including "
    "credentials); \"Export log\" writes a redacted feedback log safe to share.\n"
    "7. Language & tray: use the top-bar language button to switch between Chinese "
    "and English instantly; enable \"Tray\" to hide to the system tray while keeping "
    "the background pipe session alive. Preferences are saved automatically to "
    "config.json.\n"
    "8. This project is open-source under GPL-3.0 for personal study and research "
    "only; commercial use is prohibited. You assume all responsibility arising from "
    "its use."
)

MESSAGES: dict[str, str] = {
    # ---------------- App title / top bar ----------------
    "app.brand_name": "Astral",
    "app.window_title": "Astral",
    "app.subtitle": "Lightweight Launcher & ModLoader",
    "nav.help": "Help",
    "nav.lang_tooltip": "Switch language / 切换界面语言",
    "nav.tray": "Tray",
    "nav.home": "Home",
    "nav.mods": "Mods",
    "nav.logs": "Logs",
    "nav.settings": "Settings",

    # ---------------- Home account status / Mods / Settings ----------------
    "home.account_title": "Account status",
    "home.account_logged_in": "Credentials saved: {nickname}",
    "home.account_not_logged_in": "Not logged in (QR, Google, or Password)",
    "home.account_guid": "GUID: {guid}",
    "home.open_logs": "Open logs →",
    "home.latest_log_empty": "Ready, waiting for action…",
    "home.preview_video": "Play video",
    "home.stop_video": "Stop video",
    "home.hero_title": "Astral",
    "home.hero_tagline": "Lightweight Launch · Dual-Mode Boot · Unified ModLoader",
    "home.more_actions": "More",
    "home.mode_badge": "{mode} · {mods} mods",
    "home.mode_ucldr": "ucldr",
    "home.mode_safecut": "Safecut Direct",
    "home.quick_actions": "Quick actions",
    "logs.title": "Runtime logs",
    "logs.clear_btn": "Clear view",
    "logs.jump_latest": "Jump to latest",

    "mods.title": "Mods",
    "mods.list_title": "Installed mods",
    "mods.global_settings_title": "Global settings",
    "mods.global_summary": "Loader: {state} · {mode} · {script}",
    "mods.patch_status_label": "Game EXE modification status",
    "mods.patch_status_unpatched": "Unpatched",
    "mods.patch_status_vanilla": "Vanilla (clean)",
    "mods.patch_status_modloader": "ModLoader hook (modloader.js)",
    "mods.patch_status_modloader_legacy": "ModLoader hook (speedmod.js compatibility name)",
    "mods.patch_status_legacy_toolkit": "Legacy Toolkit hook (speedmod.js)",
    "mods.patch_status_safecut": "Safecut active (direct launch)",
    "mods.patch_status_modloader_safecut": "ModLoader + Safecut",
    "mods.patch_status_modloader_safecut_legacy": "ModLoader + Safecut (speedmod.js compatibility name)",
    "mods.patch_status_legacy_toolkit_safecut": "Legacy Toolkit + Safecut (upgrades on launch)",
    "mods.patch_status_missing": "Game exe not found",
    "mods.patch_status_unknown": "Unknown modified state",
    "mods.patch_status_checking": "Checking game executable…",
    "mods.patch_status_coming_soon": "Patches and the loader script are synced automatically on launch.",
    "mods.author_label": "by {author}",
    "mods.exe_detail_file": "Executable: {name} ({size}, SHA256 {sha})",
    "mods.exe_detail_hook": "JS entry hook: {hook} | {script}",
    "mods.exe_detail_safecut": "Safecut native patch: {state}",
    "mods.exe_detail_backup": "Vanilla backup: {backup} | Diff vs vanilla: {diff}",
    "mods.exe_detail_plan": "Next launch target: {plan}",
    "mods.hook_modloader": "modloader.js (.rsrc boot hook ready)",
    "mods.hook_speedmod_active": "speedmod.js (.rsrc boot hook ready, legacy tool compatible)",
    "mods.hook_legacy": "speedmod.js (legacy hook, upgrades on launch)",
    "mods.hook_none": "None (no JS hook)",
    "mods.script_present": "bin\\{name} present ({size})",
    "mods.script_missing": "bin\\{name} not generated",
    "mods.safecut_on": "Active (.text/.rdata popup bypass)",
    "mods.safecut_off": "Inactive (vanilla .text)",
    "mods.backup_ready": ".orig ready ({sha})",
    "mods.backup_none": "None (auto-backed up on first vanilla launch)",
    "mods.diff_bytes": "{bytes} B{sections}",
    "mods.diff_none": "0 B (identical to vanilla)",
    "mods.diff_unknown": "Unknown (no vanilla reference)",
    "mods.plan_vanilla": "Clean vanilla (ucldr + no mods)",
    "mods.plan_modloader": "ModLoader hook (ucldr + {count} mods)",
    "mods.plan_safecut": "Safecut V{tier} direct (skip ucldr + no mods)",
    "mods.plan_modloader_safecut": "ModLoader + Safecut V{tier} (skip ucldr + {count} mods)",
    "mods.master_enable_label": "Enable ModLoader (off = launch vanilla without JS mods)",
    "mods.use_ucldr_label": "Launch via ucldr (off = direct launch with auto Safecut)",
    "mods.use_ucldr_hint_on": "ucldr ON: Safecut is disabled; only the loader script hook is applied when mods are enabled",
    "mods.use_ucldr_hint_off": "ucldr OFF: Safecut is automatically activated before launch to suppress popups",
    "mods.use_legacy_script_label": "Use legacy hook name speedmod.js (for older tools that only look for speedmod.js)",
    "mods.use_legacy_script_hint_on": "Legacy hook name enabled: inject and generate bin\\speedmod.js (applies on launch)",
    "mods.use_legacy_script_hint_off": "Default hook name: inject and generate bin\\modloader.js (applies on launch)",
    "mods.refresh_btn": "Refresh",
    "mods.open_user_dir": "Open mods folder",
    "mods.open_user_dir_log": "[*] Opening mods folder: {path}",
    "mods.open_user_dir_err": "[x] Failed to open mods folder: {err}",
    "mods.empty_title": "No mods in mods/ folder",
    "mods.empty_desc": "Place mod folders (with mod.json) or standalone .js files into mods/ and click Refresh.",
    "mods.card_no_params": "No configurable parameters",
    "mods.toggle_log": "[*] Mod {mod_id} {state}",
    "mods.option_log": "[*] Mod {mod_id} option {key} = {value}",
    "mods.master_log": "[*] ModLoader master switch {state}",
    "mods.ucldr_log": "[*] ucldr launch mode {state}",
    "mods.legacy_script_log": "[*] Legacy hook name speedmod.js {state}",

    "settings.title": "Settings",
    "settings.section_game": "Game path & device info",
    "settings.section_appearance": "Appearance & language",
    "settings.section_tray": "System tray",
    "settings.section_maintenance": "Maintenance",
    "settings.language_label": "Current language: {lang}",
    "settings.tray_enable_label": "Enable system tray (ask to hide on window close)",
    "settings.tray_confirm_label": "Ask for confirmation before hiding to tray",
    "settings.section_launch_video": "Launch animation",
    "settings.launch_video_enable_label": "Play launch animation on game start",
    "settings.launch_video_volume_label": "Animation volume",
    "settings.launch_video_hint": "Set to 0% to mute; when off, launching skips auto-play (manual preview on Home still works)",
    "settings.restore_exe_btn": "Restore clean exe",
    "settings.restore_exe_hint": "Restore the unpatched original game executable from backups and remove modloader.js",
    "settings.restore_exe_unavailable": "[!] Modloader is not available yet; no patched exe to restore",
    "settings.restore_exe_ok": "[+] Restored clean game executable from backup and removed modloader.js",
    "settings.restore_exe_no_backup": "[!] No clean .orig backup found, cannot restore",
    "settings.restore_exe_err": "[x] Failed to restore clean executable: {err}",

    # ---------------- Common buttons ----------------
    "btn.launch": "Launch game",
    "btn.game_running": "Game running",
    "btn.stop": "Stop",
    "btn.renew": "Renew",
    "btn.collect_offline": "Collect offline info",
    "btn.clear_offline": "Clear offline info",
    "btn.qr_login": "QR login",
    "btn.google_login": "Google login",
    "btn.pwd_login": "Password login",
    "btn.choose_path": "Choose game path",
    "btn.export_log": "Export log",
    "btn.cancel": "Cancel",
    "btn.ok": "OK",
    "btn.login": "Log in",
    "btn.reset": "Reset",
    "btn.submit": "Submit",
    "btn.save": "Save",
    "btn.close": "Close",
    "btn.quit": "Quit",
    "btn.hide": "Hide",

    # ---------------- Main UI panels ----------------
    "panel.log_title": "Log",
    "panel.show": "Show",
    "panel.qr_title": "QR login",
    "panel.qr_placeholder": "Login QR code\nappears here",
    "panel.qr_click_hint": "Click the QR code to open the local png",
    "panel.path_unset": "Not set (Collect offline info / Choose game path)",
    "panel.exe_found": "✓ {exe} found",
    "panel.exe_missing": "✗ {exe} missing",

    # ---------------- Common state words ----------------
    "word.found": "found",
    "word.missing": "missing",
    "word.still_missing": "still missing",
    "word.found_mark": "found ✓",
    "word.missing_mark": "missing ✗",
    "word.yes": "yes",
    "word.no": "no",
    "word.qr_expired": "expired",
    "word.qr_closed": "closed",
    "word.enabled": "enabled",
    "word.disabled": "disabled",

    # ---------------- Status bar ----------------
    "status.ready": "Status: ready",
    "status.running": "Status: running…",
    "status.stop_requested": "Status: stop requested",
    "status.renewing": "Status: renewing…",
    "status.renewed": "Status: renewed",
    "status.no_creds": "Status: no credentials, please use QR login",
    "status.renew_failed": "Status: renew failed, please use QR login",
    "status.requesting_qr": "Status: requesting QR code…",
    "status.waiting_qr": "Status: waiting for phone scan…",
    "status.logged_in_qr": "Status: logged in (QR)",
    "status.waiting_google": "Status: waiting for Google auth in browser…",
    "status.logged_in_google": "Status: logged in (Google)",
    "status.logging_in_pwd": "Status: logging in with password…",
    "status.waiting_captcha": "Status: waiting for captcha…",
    "status.captcha_missing": "Status: captcha module missing",
    "status.captcha_failed": "Status: captcha failed",
    "status.login_failed": "Status: login failed",
    "status.logged_in_pwd": "Status: logged in (password)",
    "status.cancelled": "Status: cancelled",
    "status.game_already_running": "Status: game already running",
    "status.exe_missing": "Status: {exe} missing",
    "status.exchanging_token": "Status: exchanging game token…",
    "status.starting_pipe": "Status: starting pipe service…",
    "status.launching_game": "Status: launching game…",
    "status.game_running_pipe": "Status: game running (pipe keep-alive)",
    "status.launch_failed": "Status: launch failed",
    "status.collecting_offline": "Status: collecting offline info (no network)…",
    "status.game_dir_not_found": "Status: game folder not found",
    "status.offline_saved": "Status: offline info saved (no network)",
    "status.clearing_offline": "Status: clearing offline info…",
    "status.reset_done": "Status: reset to initial state",
    "status.path_set": "Status: game path set",
    "status.tray_enabled": "Status: tray mode enabled",
    "status.tray_disabled": "Status: tray mode disabled",
    "status.tray_restored": "Status: restored from tray",
    "status.github_opened": "Status: GitHub opened",
    "status.github_unconfigured": "Status: GitHub URL not configured",
    "status.log_exported": "Status: feedback log exported",
    "status.export_failed": "Status: export failed",
    "status.task_failed": "Status: task failed",
    "status.task_error": "Status: task error",
    "status.lang_switched": "Status: language switched",

    # ---------------- Dialogs ----------------
    "dlg.cred.email": "STOVE account (email)",
    "dlg.cred.password": "Password",
    "dlg.captcha.title": "Captcha — {kind} (step {step}/{total})",
    "dlg.captcha.kind_click": "Click matching shapes",
    "dlg.captcha.kind_rotate": "Rotate to align",
    "dlg.captcha.tip_click": (
        "In the picture on the left, click every pattern that matches the "
        "\"Target shape\" on the right, in order from left to right (there may be "
        "several — don't miss any or add extras, and mind the order; press "
        "\"Reset\" if you mis-click)."
    ),
    "dlg.captcha.tip_rotate": (
        "Drag the slider below (or drag left/right on the image) until the round "
        "piece in the middle lines up with the background, then click \"Submit\"."
    ),
    "dlg.captcha.clicked_count": "{count} clicked (press \"Reset\" if you mis-click)",
    "dlg.captcha.angle_value": "Angle {angle}°",
    "dlg.captcha.target_shape": "Target shape",
    "dlg.captcha.angle_label": "Angle",
    "dlg.captcha.drag_hint": "You can also drag on the image to rotate",
    "dlg.captcha.need_one_point": "Click at least one position",

    "dlg.reset.body": (
        "This deletes local credentials (state.json) and runtime files and resets "
        "the launcher to its initial state.\n"
        "You will need to log in again next time. Continue?"
    ),
    "dlg.picker.game_dir": "Choose the game install folder (the one that contains the bin sub-folder)",

    "dlg.tray.enable_title": "Enable tray mode",
    "dlg.tray.enable_body": (
        "When enabled:\n"
        "· Closing the window no longer quits; you are asked whether to hide it to the tray\n"
        "· While hidden the launcher keeps running in the background and the game session is not interrupted\n"
        "· To really quit: right-click the tray icon → Quit\n\n"
        "Enable tray mode?"
    ),
    "dlg.tray.balloon_enabled": "Tray mode enabled — closing the window will ask first",
    "dlg.tray.hide_title": "Hide to tray",
    "dlg.tray.hide_body": (
        "The window will be hidden to the tray and the launcher keeps running in "
        "the background.\n"
        "Running tasks and the game session are not interrupted.\n\n"
        "To really quit: right-click the tray icon → Quit.\n\n"
        "Hide to tray?"
    ),

    "help.default": DEFAULT_HELP,
    "help.unconfigured": (
        "No help text configured.\n\n"
        "Put plain text (multi-line is fine) into "
        "config.json → \"ui\": {{ \"help_text_en\": \"...\" }}, save, and reopen "
        "this window."
    ),

    # ---------------- Tray (tray_flet.py) ----------------
    "tray.init_timeout": "Tray window initialization timed out",
    "tray.menu_show": "Show window",
    "tray.menu_quit": "Quit",

    # ---------------- GUI runtime log ----------------
    "gui.font_missing_cfg": "gui.font_file does not exist: {path}",
    "gui.log.ready": "[*] Astral started (Flet UI)",
    "gui.log.cfg_builtin_only": "(built-in defaults only)",
    "gui.log.cfg_note": "[!] Config: {note}",
    "gui.log.ui_font": "[dbg] UI font: {font}",
    "gui.log.no_cjk_font": (
        "[!] No CJK font found, Chinese text may render with missing glyphs; "
        "install Noto Sans CJK, or put a font file into assets/fonts/"
    ),
    "gui.log.install_root_unset": (
        "not set — click \"Collect offline info\" to detect it, or "
        "\"Choose game path\" to set it manually"
    ),
    "gui.log.state_hint": "[dbg] state.json : {path} (credentials + device info; delete it = log out)",
    "gui.log.launch_tip": (
        "[dbg] Tip: Launch game = silent renew/QR → token exchange → pipe → "
        "start game, all in one click"
    ),
    "gui.log.ui_error": "[x] UI error: {err}",
    "gui.log.pump_error": "[x] Internal pump error (recovered): {err}",
    "gui.log.pipe_session_start": "[+] Game pipe session detected — game running",
    "gui.log.pipe_session_end": "[*] Game pipe session ended",
    "gui.log.dialog_open_err": "[!] Could not open dialog (another one may already be open): {err}",
    "gui.log.captcha_decode_err": "[x] Failed to decode captcha image: {err}",
    "gui.log.captcha_no_scene": "[x] Captcha scene image (m_url) missing, cannot show it",
    "gui.log.captcha_unknown_type": "[x] Unknown captcha type: {kind}",
    "gui.log.github_unconfigured": "[!] GitHub URL not configured — config.json → gui.github_url",
    "gui.log.github_open": "[*] Opening GitHub: {url}",
    "gui.log.task_busy": "[!] A task is already running, stop it first",
    "gui.log.task_assert_err": "[x] Task assertion failed: {err}",
    "gui.log.task_error": "[x] Task error: {err}",
    "gui.log.stop_requested": "[*] Stop requested (an already launched game is not affected)",
    "gui.log.state_read_err": "[dbg]   failed to read state.json: {err}",
    "gui.log.precond_header": "[*] Precondition check:",
    "gui.log.precond_root_unset": "not set (collect offline info first)",
    "gui.log.renew_no_creds": "[x] No local credentials — nothing to renew. Click \"QR login\" to log in first",
    "gui.log.renew_ok_saved": "[+] Silent renew succeeded (new credentials saved to state.json)",
    "gui.log.renew_expired": (
        "[x] Renew failed — credentials expired (logged in elsewhere with the "
        "official launcher / unused for too long). Click \"QR login\" to log in again"
    ),
    "gui.log.qr_intro": "[*] QR login: fresh login, no local credentials needed (also use it when credentials expired)",
    "gui.log.qr_scan_prompt": "[*] Scan with the STOVE mobile app (QR code is shown on the right)",
    "gui.log.qr_regenerating": "[-] QR code {reason} — regenerating",
    "gui.log.qr_cancelled": "[*] QR login cancelled",
    "gui.log.qr_ok": "[+] QR login succeeded member_no={member_no} guid={guid} (launcher level) nickname={nickname}",
    "gui.log.google_intro": "[*] Google login: opening default browser for authorization…",
    "gui.log.google_open_browser": "[*] Opened browser for Google login (open manually if needed): {url}",
    "gui.log.google_cancelled": "[*] Google login cancelled",
    "gui.log.google_ok": "[+] Google login succeeded member_no={member_no} guid={guid} (launcher level) nickname={nickname}",
    "gui.log.pwd_intro": "[*] Password login (provider_cd=SO)",
    "gui.log.cancelled": "[*] Cancelled",
    "gui.log.login_failed": "[x] Login failed code={code} msg={msg}",
    "gui.log.captcha_required": "[!] Server requires a captcha (49700) — opening captcha window",
    "gui.log.captcha_unavailable": "[x] Captcha module unavailable: {err}",
    "gui.log.captcha_not_passed": "[x] Captcha not passed",
    "gui.log.captcha_got_token": "[*] Got captcha token ({length} chars), retrying login…",
    "gui.log.captcha_still_failed": "[x] Still failing with captcha code={code} msg={msg}",
    "gui.log.captcha_token_invalid": "    code=49703 = captcha token is not valid",
    "gui.log.captcha_token_rejected": "    ⇒ token rejected: wrong header name, or expired / already used",
    "gui.log.pwd_ok": "[+] Password login succeeded member_no={member_no} guid={guid} (launcher level) nickname={nickname}",
    "gui.log.creds_saved": "[dbg] Credentials saved to state.json",
    "gui.log.game_session_active": "[!] A game session is active — close the game or click Stop first",
    "gui.log.game_exe_missing": (
        "[x] Game install path / {exe} missing — click \"Collect offline info\" to "
        "detect it, \"Choose game path\" to set it manually, or edit config.json → "
        "game.install_root"
    ),
    "gui.log.silent_renew_ok": "[+] Silent renew succeeded",
    "gui.log.login_ok": "[+] Login succeeded member_no={member_no} guid={guid} (launcher level) nickname={nickname}",
    "gui.log.exchange_failed_warn": "[!] Token exchange failed — continuing, the game backend will very likely return 41002",
    "gui.log.ri_check_ok": "[*] REQUIRED_INFO self-check passed ({count} fields) access len={length}",
    "gui.log.cancelled_pipe_kept": "[*] Cancelled (pipe keeps listening)",
    "gui.log.game_launched": "[+] Game launched (main executable started directly)",
    "gui.log.launch_criterion": (
        "[dbg] Success criterion: Base_SetGameProfileCpp appears in "
        "%LOCALAPPDATA%\\STOVEPCSDK3\\logs\\STOVE_CHAOSZERO\\BaseSDK_*.log"
    ),
    "gui.log.launch_failed": "[x] Launch failed",
    "gui.log.offline_written": "[+] Offline info written to json: {path}",
    "gui.log.game_dir_locate_failed": (
        "[x] Could not locate the game folder — click \"Choose game path\", or edit "
        "game.install_root in config.json (the folder that contains bin)"
    ),
    "gui.log.install_root_detected": "[*] Install path detected: {root} — writing to config.json",
    "gui.log.install_root_applied": "[+] Saved and applied ({exe} {state})",
    "gui.log.config_write_err": "[x] Failed to write config.json: {err}",
    "gui.log.reset_root_cleared": "{path} (game.install_root → empty)",
    "gui.log.reset_files_removed": "[+] Removed {count} local file(s), reset to initial state:",
    "gui.log.reset_next_hint": (
        "[*] Next launch starts with a fresh (QR) login; install_root cleared — use "
        "\"Collect offline info\" to detect the install path again"
    ),
    "gui.log.export_err": "[x] Failed to export feedback log: {err}",
    "gui.log.export_ok": "[+] Feedback log exported (redacted, safe to share): {path}",
    "gui.log.export_plain_note": "[dbg] The on-screen log is plain text (contains credentials); share the file above instead",
    "gui.log.video_missing": "[!] Launch animation missing (assets/videos/launch*.<mp4/webm/mkv/...>), skipped",
    "gui.log.no_video_assets": "no launch animation files",
    "gui.log.video_unavailable": "[!] Launch animation unavailable: {err}",
    "gui.log.video_play_err": "[!] Launch animation failed to play: {err}",
    "gui.log.qr_read_err": "[!] Failed to read QR: {err}",
    "gui.log.qr_open_local": "[*] Opening local QR code: {path}",
    "gui.log.qr_none_local": "[dbg] No local qr.png yet (panel empty)",
    "gui.log.qr_generated": "[+] QR code generated: {path} ({size} bytes)",
    "gui.log.qr_unlink_err": "[!] Could not delete the QR file (maybe an image viewer has it open; close it and retry): {path} ({err})",
    "gui.log.choose_path_prompt": "[*] Choose game path: pick the game install folder in the dialog (the one that contains bin)",
    "gui.log.picker_open_err": "[x] Failed to open folder picker: {err}",
    "gui.log.choose_path_cancelled": "[*] Game path selection cancelled",
    "gui.log.choose_path_exe_warn": (
        "[!] {exe} not found in this folder ({detail}) — saving anyway; "
        "make sure you chose the folder that contains bin"
    ),
    "gui.log.choose_path_ok": "[+] Game path set: {root} ({exe} {state})",
    "gui.log.tray_enable_err": "[x] Failed to enable tray: {err}",
    "gui.log.tray_enabled": "[*] Tray mode enabled: closing the window will ask whether to hide it",
    "gui.log.tray_icon_err": "[!] Tray icon registration failed (Shell_NotifyIcon returned an error), no icon will appear in the system tray",
    "gui.log.tray_wine_warn": "[!] Under Wine/Proton the tray icon relies on Wine's system tray bridge and often does not show up on desktops such as KDE Plasma",
    "gui.log.tray_disabled": "[*] Tray mode disabled: closing the window quits",
    "gui.log.hidden_to_tray": "[*] Hidden to tray — still running in the background, game session kept",
    "gui.log.lang_switched_en": "[*] UI language switched to English",
    "gui.log.lang_switched_zh": "[*] UI language switched to Chinese",
    "gui.log.launch_video_toggle": "[*] Launch animation {state}",
    "gui.log.launch_video_volume": "[*] Launch animation volume set to {volume}%",

    # ---------------- Workflow stages ----------------
    "stage.startup": "startup",
    "stage.silent_renew": "silent renew",
    "stage.qr_login": "QR login",
    "stage.google_login": "Google login",
    "stage.pwd_login": "password login",
    "stage.launch_game": "launch game",
    "stage.collect_offline": "collect offline info",
    "stage.token_renew": "token renewal",
    "stage.token_exchange": "game token exchange",

    # ---------------- captcha.py ----------------
    "captcha.not_base64": "<not base64>",
    "captcha.no_key": "[captcha] keys response has no captcha_key: {data}",
    "captcha.round_failed": "[captcha] round {attempt} not passed, retrying",
    "captcha.step_info": "[captcha] type={kind}  step {step}/{total}",
    "captcha.answer_err": "[captcha] error while answering: {err!r}",
    "captcha.user_cancelled": "[captcha] cancelled by user",
    "captcha.submitting": "[captcha] submitting answer (decoded: {decoded})",
    "captcha.got_token": "[captcha] got token ({length} chars)",
    "captcha.code0_no_token": "[captcha] code=0 but no token: {data}",
    "captcha.more_steps": "[captcha] another step follows, continuing",
    "captcha.wrong_answer": "[captcha] wrong answer, fetching a new challenge",
    "captcha.unexpected_resp": "[captcha] unexpected response: {data}",
    "captcha.builtin_ui_err": "[captcha] could not load the built-in window ({err}), please provide ui_ask",
    "captcha.selftest_encode": "=== answer encoding self-test ===",
    "captcha.selftest_decode": "=== decode check ===",

    # ---------------- czn_lite.py: config parsing ----------------
    "cfg.decoded_as": "config decoded as {enc}",
    "cfg.fixed_backslash": "auto-fixed: single backslashes in path keys taken literally",
    "cfg.backslash_still_err": "still failing after normalizing path keys: {err}",
    "cfg.strict_parse_err": "strict parse failed: {err}",
    "cfg.fixed_trailing_comma": "auto-fixed: removed trailing commas",
    "cfg.comma_still_err": "still failing after removing trailing commas: {err}",
    "cfg.fixed_both": "auto-fixed: single backslashes + trailing commas",
    "cfg.both_still_err": "still failing after normalizing path keys + removing trailing commas: {err}",
    "cfg.fixed_escape": "auto-fixed: invalid escape sequences",
    "cfg.generic_still_err": "still failing after generic fixes: {err}",
    "cfg.fallback_defaults": "config could not be parsed, using built-in defaults",
    "cfg.not_json_object": "config top level is not a JSON object, ignored",
    "cfg.not_found": "config.json not found: {path}",
    "cfg.read_err": "error reading config.json: {err!r}",

    # ---------------- czn_lite.py: session & feedback logs ----------------
    "report.session_header": "Astral session log (redacted)\n",
    "report.session_meta": "started {time} | version {version} | redaction {redaction}\n",
    "report.unspecified": "(unspecified)",
    "report.redact_off": "off (plain text)",
    "report.redact_on": "on",
    "report.title": "Astral feedback log",
    "report.generated_at": "Generated : {time}",
    "report.version": "Version   : {version}",
    "report.executable": "Executable: {exe}",
    "report.frozen": "Frozen    : {frozen}",
    "report.redaction": "Redaction : {state}",
    "report.state_unredacted": "★ NOT redacted (contains plain-text credentials, do not share)",
    "report.state_redacted": "redacted, safe to share",
    "report.note": (
        "Note      : redacted per field: tokens/passwords keep only their length, "
        "emails keep the first letter and domain, member_no/guid keep the last few "
        "digits, session IDs keep the first 8 chars."
    ),
    "report.section_env": "---- environment snapshot ----",
    "report.section_events": "---- events ----",

    # ---------------- czn_lite.py: install path & detection ----------------
    "path.stripped_quotes": "stripped whitespace/quotes: {raw!r} -> {cleaned!r}",
    "path.slash_converted": "forward slashes converted to backslashes",
    "path.up_from_exe": "pointed at the exe, going up two levels to the game root",
    "path.up_from_bin": "pointed at bin, going up one level to the game root",
    "path.normpath": "normpath: {before!r} -> {after!r}",
    "path.empty_root": "install_root is empty",
    "path.not_windows": "not running on Windows",
    "path.reg_read_err": "registry {sub} read failed: {err}",
    "path.reg_empty": "registry GamePath is empty",
    "path.reg_source": "registry {sub}\\GamePath",
    "path.reg_no_exe": "game executable not found under registry GamePath={gp!r} ({detail})",
    "path.detect_all_failed": "all attempts failed — set game.install_root in config.json",
    "path.trace_reg": "registry: {note}",
    "path.trace_drives": "drives: {drives}",
    "path.trace_target": "probe target: {target}",
    "path.trace_err": "error {pat} -> {err!r}",
    "path.trace_hit": "hit {pat} -> {found}",
    "path.trace_no_match": "no probe pattern matched ({patterns} patterns × {drives} drives)",

    # ---------------- czn_lite.py: credentials / registry / auth ----------------
    "auth.migrated_legacy": "[+] Migrated old credentials: {src} -> {dst}",
    "auth.migrate_err": "[!] Old credential migration failed (launch not affected): {err}",
    "auth.caller_generated": "[*] Fresh environment: generated and saved a CallerDetail install fingerprint",
    "auth.caller_write_err": "[!] Failed to write CallerDetail to the registry (this request still uses the generated value): {err}",
    "auth.caller_rotated": "[*] CallerDetail rotated (self-healing retry)",
    "auth.caller_rotate_err": "[!] Failed to write rotated CallerDetail to the registry: {err}",
    "auth.machine_guid_err": "[!] Failed to read MachineGuid: {err}",
    "auth.imported_guid": "[+] Imported guid from the official launcher log: {guid}",
    "auth.pine_key_err": "PINE key must be 16 bytes (32 hex)",
    "auth.non_json_resp": "[{tag}] non-JSON response {status}: {body}",
    "auth.image_captcha_req": "[!] Server requires an image captcha",
    "auth.captcha_3_fails": "[signin] captcha failed three times",
    "auth.captcha_no_url": "[captcha] server returned no captcha image URL, captcha flow unavailable; please use QR login",
    "auth.captcha_saved": "[+] Captcha image saved: {path} ({size} bytes)",
    "auth.captcha_input_prompt": "Captcha image opened, enter the characters shown: ",
    "auth.captcha_no_token": "[captcha] no token in verify response: {data}",
    "auth.captcha_cleaned": "[*] Temporary captcha image removed: {path}",
    "auth.no_rt_skip": "[!] No refresh_token available, skipping renew",
    "auth.renew_failed": "[!] Renew failed code={code} msg={msg}",
    "auth.renew_44010": "[!] 44010 means this refresh_token is no longer valid (the same account logged in elsewhere with the official launcher, or it was unused for too long); please log in again with QR",
    "auth.renew_ok": "[+] Renew succeeded: member_no={member_no} user_id={user_id}",
    "auth.gc_tid_dbg": "[dbg][gc/check] Transaction-ID = device_key = {tid} (same for the whole session)",
    "auth.launcher_token_len": "[+] Launcher-level token length {length} (only this level passes gc/check auth)",
    "auth.game_token_ok": "[+] Game-level token exchanged, length {length}",
    "auth.gc_no_token": "[!] gc/v1.4/check returned no token (HTTP {status}; 401=auth failed, 400000=wrong token level), falling back to the launcher-level token",
    "auth.gc_err_fallback": "[!] gc/v1.4/check error, falling back to the launcher-level token: {err}",
    "auth.no_rt_for_game": "[!] No refresh_token, cannot exchange a game-level token",
    "auth.refresh_failed": "[!] Refresh failed code={code} msg={msg}",
    "auth.fallback_refresh_ok": "[+] Fallback refresh succeeded: member_no={member_no} user_id={user_id}",
    "auth.game_token_applied": "[+] Game-level token applied: guid={guid} member_no={member_no}",
    "auth.guid_unresolved": "[!] Could not determine guid, the game login will very likely fail with 41002; you can set \"guid\": \"...\" in state.json explicitly",
    "auth.no_official_ri": "[!] No plain REQUIRED_INFO in the official log, reg_dt/birth_dt may be missing (41002 risk)",
    "auth.filled_from_official": "[+] Filled account fields from the official log: {fields}",
    "auth.silent_renew_err": "[!] Silent renew failed: {err}",

    # ---------------- czn_lite.py: pipe & game launch ----------------
    "pipe.listening": "[pipesrv] listening on {pipe}",
    "pipe.unknown_pkt": "[pipesrv] ignoring unknown packet {packet}",
    "pipe.session_err": "[pipesrv] session error: {err}",
    "pipe.game_exited_log": "[pipesrv] game process {pid} exited, cancelling pending read to end the session",
    "pipe.game_exited_ev": "game process exited, ending pipe session",
    "pipe.got_1000": "[pipesrv] received 1000 handshake ({size} bytes)",
    "pipe.1000_content": "[dbg][pipesrv] 1000 content: {text}",
    "pipe.no_pubkey": "[pipesrv] no publicKey in 1000: {keys}",
    "pipe.pubkey_ok": "[pipesrv] public key received ({length} chars)",
    "pipe.handshake_done": "[pipesrv] handshake complete (2000/2001 sent)",

    "launch.cannot_launch": "[x] Cannot launch: game folder not set or {exe} does not exist",
    "launch.expected_exe": "    expected {exe} = {detail}",
    "launch.dir_exists": "    folder exists = {exists}",
    "launch.bin_exists": "    bin inside    = {exists}",
    "launch.set_root_hint": "    Hint: set game.install_root in config.json (the folder that contains bin).",
    "launch.shellexec_ok": "[launch] game process created (ShellExecuteExW, handle {handle})",
    "launch.shellexec_err": "[!] ShellExecuteExW failed (Win32 error {code}), falling back to CreateProcessW",
    "launch.shellexec_timeout": "[!] ShellExecuteExW did not return within {seconds} s (maybe blocked by a leftover process or a hidden dialog)",
    "launch.already_running": "[+] {exe} is already running, treating as launched",
    "launch.createproc_ok": "[launch] game process created (CreateProcessW, pid={pid})",
    "launch.failed_detail": "[x] Launch failed: {err} (file={file} dir={dir})",
    "launch.ucldr_missing": "[x] ucldr loader not found: {exe}",
    "launch.ucldr_ok": "[launch] Game launched via ucldr (pid={pid})",
    "launch.uac_fallback": "[launch] Elevation required (WinError 740), launched via UAC runas",
    "launch.diag_stdout": "[launch] diagnostic mode: stdout/stderr → {path}",
    "launch.main_pid": "[launch] main executable pid={pid}",
    "launch.no_game_token_warn": "[!] No game-level token, falling back to launcher level (the game backend will return 41002)",
    "ri.missing_field": "[REQUIRED_INFO] missing required field {key}",
    "ri.not_numeric": "[REQUIRED_INFO] {key} must be a numeric string, got {value}",
    "ri.unknown_field": "[!] REQUIRED_INFO has unknown field {key} (not in the protocol table)",

    # ---------------- czn_lite.py: self-test & CLI ----------------
    "cli.dryrun_banner": "=== DRY RUN: pipe handshake + environment assembly check ===",
    "cli.dryrun_env_ok": "[+] Environment assembled OK ({count} variables, game-level token)",
    "cli.dryrun_mguid_err": "failed to read MachineGuid",
    "cli.not_windows": "<not Windows>",
    "cli.dryrun_ri_ok": "[+] REQUIRED_INFO check OK ({count} fields, game-level token)",
    "cli.dryrun_aes_err": "aesKey must be at least 32 characters",
    "cli.dryrun_pipe_ok": "[+] Pipe handshake self-test OK (1000→2000→2001, 1001 receive-only)",
    "cli.dryrun_shellexec": "[+] ShellExecute params: file={file} dir={dir} (no arguments)",
    "cli.dryrun_exe_exists": "[+] {exe} exists: {exists}",
    "cli.desc": "Astral console version (shares the core logic with the GUI)",
    "cli.arg_keepalive": "only run the pipe keep-alive service (for an already running game)",
    "cli.arg_dryrun": "self-test: check pipe handshake and environment assembly, no login / network",
    "cli.arg_offline": "offline: build diagnostics from state.json only, never rotates credentials",
    "cli.arg_nolaunch": "stop after login and token exchange, don't launch the game",
    "cli.arg_guid": "explicit guid for REQUIRED_INFO (imported automatically by default)",
    "cli.arg_capture": "diagnostics: redirect the game's stdout to a file",
    "cli.arg_lang": "UI language (default: config.json → gui.language)",
    "cli.offline_mode": "[*] --offline: building diagnostics from state.json only, no network",
    "cli.no_creds_qr": "[*] No valid credentials, starting QR login (STOVE mobile app)",
    "cli.qr_saved": "[+] QR code saved: {path} ({size} bytes)",
    "cli.qr_url": "[+] QR URL: {url}",
    "cli.qr_regenerating": "[-] QR code {reason}, regenerating",
    "cli.qr_cleaned": "[*] Temporary QR code removed: {path}",
    "cli.login_ok": "[+] Login succeeded member_no={member_no} guid={guid} (launcher level) nickname={nickname}",
    "cli.exchanging_token": "[*] Exchanging game-level token: signin(RT) → gc/v1.4/check…",
    "cli.exchange_failed": "[!] Token exchange failed, the game backend will very likely return 41002",
    "cli.ri_ok": "[*] REQUIRED_INFO self-check passed ({count} fields)",
    "cli.ri_summary": "    guid={guid} member_no={member_no} provider_cd={provider_cd} token length={length}",
    "cli.env_ok": "[*] Environment assembled ({count} variables)",
    "cli.keepalive_offline_err": "[!] --keepalive-only needs real tokens and cannot be combined with --offline",
    "cli.keepalive_only": "[*] --keepalive-only: running the pipe keep-alive service only (no game launch)",
    "cli.pipe_keepalive_wait": "[*] Pipe keep-alive running, Ctrl+C to quit",
    "cli.exit": "\n[*] Exit",
    "cli.stop_before_launch": "[*] --offline/--no-launch: stopping before launch",
    "cli.launching_in_3s": "[*] Launching the game in 3 seconds…",
    "cli.game_launched": "[+] Game launched (main executable started directly)",
    "cli.launch_failed": "[-] Launch failed",
    "cli.main_keepalive_wait": "[*] Keeping the main process alive, Ctrl+C to quit (the game keeps running)",
}
