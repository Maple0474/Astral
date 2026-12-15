# -*- coding: utf-8 -*-
"""Modal dialogs for confirmations, credentials, interactive captcha, and help."""
from __future__ import annotations

from typing import Callable

import flet as ft

from core import config, i18n
from core.i18n import t
from ui.components.theme import C_DIM, C_FG, C_OK, pil_from_bytes, pil_to_png


def show_dialog_safe(page: ft.Page, dlg: ft.AlertDialog, log_msg: Callable) -> None:
    try:
        page.show_dialog(dlg)
    except RuntimeError as e:
        log_msg("gui.log.dialog_open_err", err=e)


async def ui_confirm(page: ft.Page, title: str, text: str, log_msg: Callable) -> bool:
    fut = page.loop.create_future()

    def resolve(v):
        if not fut.done():
            fut.set_result(v)

    def close(v):
        resolve(v)
        page.pop_dialog()

    dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text(title),
        content=ft.Container(ft.Text(text, size=13), width=430),
        actions=[
            ft.TextButton(t("btn.cancel"), on_click=lambda e: close(False)),
            ft.FilledButton(t("btn.ok"), on_click=lambda e: close(True)),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )
    dlg.on_dismiss = lambda e: resolve(False)
    show_dialog_safe(page, dlg, log_msg)
    return await fut


async def ui_choice(
    page: ft.Page,
    title: str,
    text: str,
    choices: list[tuple],
    log_msg: Callable,
    cancel_value=None,
):
    fut = page.loop.create_future()

    def resolve(v):
        if not fut.done():
            fut.set_result(v)

    def close(v):
        resolve(v)
        page.pop_dialog()

    actions = []
    for value, label, primary in choices:
        btn_cls = ft.FilledButton if primary else ft.TextButton
        actions.append(btn_cls(label, on_click=lambda e, v=value: close(v)))
    dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text(title),
        content=ft.Container(ft.Text(text, size=13), width=430),
        actions=actions,
        actions_alignment=ft.MainAxisAlignment.END,
    )
    dlg.on_dismiss = lambda e: resolve(cancel_value)
    show_dialog_safe(page, dlg, log_msg)
    return await fut


async def ui_credentials(page: ft.Page, log_msg: Callable):
    fut = page.loop.create_future()
    e_uid = ft.TextField(label=t("dlg.cred.email"), width=380, autofocus=True)
    e_pwd = ft.TextField(
        label=t("dlg.cred.password"),
        width=380,
        password=True,
        can_reveal_password=True,
    )

    def resolve(v):
        if not fut.done():
            fut.set_result(v)

    def close(v):
        resolve(v)
        page.pop_dialog()

    def ok(_e=None):
        u, p_ = (e_uid.value or "").strip(), e_pwd.value or ""
        if not u or not p_:
            return
        close((u, p_))

    e_uid.on_submit = lambda e: e_pwd.focus()
    e_pwd.on_submit = lambda e: ok()
    dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text(t("btn.pwd_login")),
        content=ft.Column([e_uid, e_pwd], spacing=10, tight=True),
        actions=[
            ft.TextButton(t("btn.cancel"), on_click=lambda e: close(None)),
            ft.FilledButton(t("btn.login"), on_click=ok),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )
    dlg.on_dismiss = lambda e: resolve(None)
    show_dialog_safe(page, dlg, log_msg)
    return await fut


async def ui_show_captcha(page: ft.Page, step, log_msg: Callable):
    from PIL import Image as PILImage

    from launcher.captcha import encode_click, encode_rotate

    fut = page.loop.create_future()

    def resolve(v):
        if not fut.done():
            fut.set_result(v)

    def close(v):
        resolve(v)
        page.pop_dialog()

    try:
        m_img = pil_from_bytes(step.m_bytes)
        p_img = pil_from_bytes(step.p_bytes) if step.p_bytes else None
    except Exception as e:
        log_msg("gui.log.captcha_decode_err", err=e)
        return None
    if m_img is None:
        log_msg("gui.log.captcha_no_scene")
        return None

    page_w = page.width or 1180
    avail_w = max(420, min(640, page_w - 360))
    avail_h = 470
    scale = min(avail_w / m_img.width, avail_h / m_img.height)
    scale = max(1.6, min(scale, 3.0))
    disp_w, disp_h = int(m_img.width * scale), int(m_img.height * scale)

    if step.type == "click":
        kind_label = t("dlg.captcha.kind_click")
        tip = t("dlg.captcha.tip_click")
        points: list[tuple[int, int]] = []
        markers = ft.Stack(width=disp_w, height=disp_h)
        state = ft.Text(t("dlg.captcha.clicked_count", count=0), size=12, color=C_DIM)
    elif step.type == "rotate":
        kind_label = t("dlg.captcha.kind_rotate")
        tip = t("dlg.captcha.tip_rotate")
        angle = [0]
        state = ft.Text(
            t("dlg.captcha.angle_value", angle=0),
            size=20,
            weight=ft.FontWeight.BOLD,
            color=C_OK,
        )
    else:
        log_msg("gui.log.captcha_unknown_type", kind=step.type)
        return None

    stage_img = ft.Image(
        src=pil_to_png(m_img),
        width=disp_w,
        height=disp_h,
        fit=ft.BoxFit.FILL,
        gapless_playback=True,
    )

    if step.type == "rotate":
        piece_img = ft.Image(
            src=pil_to_png(p_img) if p_img is not None else pil_to_png(m_img),
            width=int(p_img.width * scale),
            height=int(p_img.height * scale),
            fit=ft.BoxFit.FILL,
            rotate=0.0,
            gapless_playback=True,
        )
        stage_content = [stage_img, piece_img]
    else:
        piece_img = None
        stage_content = [stage_img, markers]

    stage = ft.GestureDetector(
        content=ft.Stack(
            stage_content,
            alignment=ft.Alignment.CENTER,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
        ),
        width=disp_w,
        height=disp_h,
    )

    def redraw_markers():
        markers.controls.clear()
        for i, (x, y) in enumerate(points, 1):
            cx, cy = x * scale, y * scale
            markers.controls.append(
                ft.Container(
                    width=26,
                    height=26,
                    left=cx - 13,
                    top=cy - 13,
                    border_radius=13,
                    border=ft.Border.all(3, "#ff3b30"),
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(
                        str(i), size=12, color="#ff3b30", weight=ft.FontWeight.BOLD
                    ),
                )
            )
        markers.update()
        state.value = t("dlg.captcha.clicked_count", count=len(points))
        state.update()

    def on_tap(e: ft.TapEvent):
        if step.type != "click":
            return
        x = int(round(e.local_position.x / scale))
        y = int(round(e.local_position.y / scale))
        if 0 <= x < m_img.width and 0 <= y < m_img.height:
            points.append((x, y))
            redraw_markers()

    def on_drag(e: ft.DragUpdateEvent):
        if step.type != "rotate":
            return
        set_angle(angle[0] + e.local_delta.x * 0.8)

    stage.on_tap_up = on_tap
    stage.on_horizontal_drag_update = on_drag

    side_controls = []
    if p_img is not None:
        p_work = p_img
        if p_work.mode == "RGBA":
            bb = p_work.split()[-1].getbbox()
            if bb and (bb[2] - bb[0]) > 2 and (bb[3] - bb[1]) > 2:
                p_work = p_work.crop(bb)
        tgt_w = 248
        tgt_h = max(1, int(p_work.height * tgt_w / p_work.width))
        if tgt_h > 300:
            tgt_h = 300
            tgt_w = max(1, int(p_work.width * tgt_h / p_work.height))
        pv = p_work.resize((tgt_w, tgt_h))
        bg = PILImage.new("RGB", pv.size, (255, 255, 255))
        if pv.mode == "RGBA":
            bg.paste(pv, (0, 0), pv)
        else:
            bg.paste(pv, (0, 0))
        side_controls += [
            ft.Text(t("dlg.captcha.target_shape"), size=12, color=C_DIM),
            ft.Image(src=pil_to_png(bg), width=tgt_w, height=tgt_h),
        ]
    slider = None
    if step.type == "rotate":
        slider = ft.Slider(
            min=0, max=359, divisions=359, value=0, width=248, label="{value}°"
        )
        side_controls += [
            ft.Text(t("dlg.captcha.angle_label"), size=12, color=C_DIM),
            state,
            slider,
            ft.Text(t("dlg.captcha.drag_hint"), size=11, color=C_DIM),
        ]
    else:
        side_controls += [state]

    def set_angle(value):
        angle[0] = int(value) % 360
        if piece_img is not None:
            piece_img.rotate = angle[0] * 3.141592653589793 / 180.0
            piece_img.update()
        if slider is not None and int(slider.value or 0) != angle[0]:
            slider.value = angle[0]
            slider.update()
        state.value = t("dlg.captcha.angle_value", angle=angle[0])
        state.update()

    def on_slider(e):
        set_angle(e.control.value)

    def reset(_e=None):
        if step.type == "click":
            points.clear()
            redraw_markers()
        else:
            set_angle(0)

    if slider is not None:
        slider.on_change = on_slider

    def submit(_e=None):
        if step.type == "click":
            if not points:
                state.value = t("dlg.captcha.need_one_point")
                state.update()
                return
            close(encode_click(points))
        else:
            close(encode_rotate(angle[0]))

    dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text(
            t(
                "dlg.captcha.title",
                kind=kind_label,
                step=step.current_step,
                total=step.total_steps,
            ),
            size=15,
        ),
        content=ft.Container(
            width=min(disp_w + 300, page_w - 40),
            content=ft.Column(
                [
                    ft.Text(tip, size=12.5, color=C_FG),
                    ft.Row(
                        [
                            stage,
                            ft.Column(side_controls, spacing=8, tight=True),
                        ],
                        spacing=16,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                ],
                spacing=10,
                tight=True,
            ),
        ),
        actions=[
            ft.TextButton(
                content=ft.Text(t("btn.reset"), no_wrap=True),
                height=40,
                style=ft.ButtonStyle(
                    padding=ft.Padding.symmetric(horizontal=16, vertical=0)
                ),
                on_click=reset,
            ),
            ft.Container(width=8),
            ft.TextButton(
                content=ft.Text(t("btn.cancel"), no_wrap=True),
                height=40,
                style=ft.ButtonStyle(
                    padding=ft.Padding.symmetric(horizontal=16, vertical=0)
                ),
                on_click=lambda e: close(None),
            ),
            ft.Container(width=8),
            ft.FilledButton(
                content=ft.Text(t("btn.submit"), no_wrap=True),
                width=132,
                height=40,
                on_click=submit,
            ),
        ],
        actions_padding=ft.Padding.only(left=8, right=8, bottom=10),
        actions_alignment=ft.MainAxisAlignment.END,
    )
    dlg.on_dismiss = lambda e: resolve(None)
    show_dialog_safe(page, dlg, log_msg)
    return await fut


def open_help_dialog(page: ft.Page, log_msg: Callable) -> None:
    cfg_key = "help_text_en" if i18n.is_en() else "help_text"
    text = (config.get("ui", cfg_key, default="") or "").strip()
    if not text:
        text = t("help.default").strip() or t("help.unconfigured")
    dlg = ft.AlertDialog(
        title=ft.Text(t("nav.help")),
        content=ft.Container(
            width=620,
            height=440,
            content=ft.Column(
                [ft.Text(text, size=13, selectable=True)],
                scroll=ft.ScrollMode.AUTO,
                tight=False,
            ),
        ),
        actions=[
            ft.FilledButton(
                t("btn.close"), on_click=lambda e: page.pop_dialog()
            )
        ],
    )
    show_dialog_safe(page, dlg, log_msg)
