# -*- coding: utf-8 -*-
"""Toolkit RES(242, 241) in-place equal-size boot.js patcher (pure stdlib + in-memory)."""
from __future__ import annotations

import io
import struct
import zipfile

from modloader.boot_jbin import (
    LEGACY_SCRIPT_NAME,
    LOADER_SCRIPT_NAME,
    SCRIPT_NAMES,
    build_patched_boot_blob_bytes,
)
from modloader.pe_utils import PE, PEError
from modloader.plpck import build_plpck, parse_plpck_dict
SCBZ_MAGIC = b"SCBZ\x5a"
SCBZ_HDR_LEN = 9
_XOR_TABLE = bytes(i ^ 0x5A for i in range(256))


def xor_5a(buf: bytes) -> bytes:
    return buf.translate(_XOR_TABLE)


def find_res_242_entry(exe_bytes: bytes) -> tuple[int, int, int]:
    pe = PE(exe_bytes)
    return pe.find_resource_entry(242, 241, 1033)


def _read_boot_val(exe_bytes: bytes) -> bytes | None:
    try:
        _, payload_off, payload_sz = find_res_242_entry(exe_bytes)
    except PEError:
        return None
    hdr = exe_bytes[payload_off : payload_off + SCBZ_HDR_LEN]
    if hdr[:5] != SCBZ_MAGIC:
        return None
    zbytes = xor_5a(exe_bytes[payload_off + SCBZ_HDR_LEN : payload_off + payload_sz])
    try:
        with zipfile.ZipFile(io.BytesIO(zbytes), "r") as zf:
            init_jbin = zf.read("pre/bin/x86_64/init.jbin")
    except (zipfile.BadZipFile, KeyError):
        return None
    if not init_jbin:
        return None
    _, _, _, entries = parse_plpck_dict(init_jbin)
    boot_entry = entries.get("boot.js")
    return boot_entry[1] if boot_entry else None


def detect_js_hook(exe_bytes: bytes) -> str:
    """Detect injected JS hook script name ('modloader.js' | 'speedmod.js' | 'none')."""
    boot_val = _read_boot_val(exe_bytes)
    if not boot_val:
        return "none"
    for script_name in SCRIPT_NAMES:
        if script_name.encode("ascii") in boot_val:
            return script_name
    return "none"


def has_toolkit_hook(exe_bytes: bytes) -> bool:
    """Return True if RES(242, 241) init.jbin boot.js loads modloader.js."""
    return detect_js_hook(exe_bytes) == LOADER_SCRIPT_NAME


def is_exe_vanilla(exe_bytes: bytes, payload_off: int | None = None, payload_sz: int | None = None) -> bool:
    """Return True if RES(242, 241) matches unmodified vanilla structure."""
    if payload_off is None or payload_sz is None:
        _, payload_off, payload_sz = find_res_242_entry(exe_bytes)
    hdr = exe_bytes[payload_off : payload_off + SCBZ_HDR_LEN]
    if hdr[:5] != SCBZ_MAGIC:
        return False
    zbytes = xor_5a(exe_bytes[payload_off + SCBZ_HDR_LEN : payload_off + payload_sz])
    try:
        with zipfile.ZipFile(io.BytesIO(zbytes), "r") as zf:
            if "pre/dummy_padding.bin" in zf.namelist():
                return False
            init_jbin = zf.read("pre/bin/x86_64/init.jbin")
    except (zipfile.BadZipFile, KeyError):
        return False
    if not init_jbin:
        return False
    _, _, _, entries = parse_plpck_dict(init_jbin)
    if "boot.js" not in entries:
        return False
    boot_val = entries["boot.js"][1]
    return all(name.encode("ascii") not in boot_val for name in SCRIPT_NAMES)


def _assemble_zip(entries_list: list[tuple[zipfile.ZipInfo, bytes]], pad_len: int | None) -> bytes:
    out_bio = io.BytesIO()
    with zipfile.ZipFile(out_bio, "w", compression=zipfile.ZIP_STORED) as zout:
        for orig_zi, raw_entry in entries_list:
            new_zi = zipfile.ZipInfo(filename=orig_zi.filename, date_time=orig_zi.date_time)
            new_zi.compress_type = zipfile.ZIP_STORED
            new_zi.create_system = orig_zi.create_system
            new_zi.create_version = orig_zi.create_version
            new_zi.extract_version = orig_zi.extract_version
            new_zi.flag_bits = orig_zi.flag_bits
            new_zi.external_attr = orig_zi.external_attr
            new_zi.internal_attr = orig_zi.internal_attr
            zout.writestr(new_zi, raw_entry)
        if pad_len is not None:
            pad_zi = zipfile.ZipInfo(
                filename="pre/dummy_padding.bin", date_time=(2026, 1, 1, 0, 0, 0)
            )
            pad_zi.compress_type = zipfile.ZIP_STORED
            zout.writestr(pad_zi, b"\x00" * pad_len)
    return out_bio.getvalue()


def build_exact_size_patched_zip(
    orig_zip_bytes: bytes,
    boot_patched_blob: bytes,
    target_size: int,
) -> bytes:
    entries_list: list[tuple[zipfile.ZipInfo, bytes]] = []
    with zipfile.ZipFile(io.BytesIO(orig_zip_bytes), "r") as zin:
        for zi in zin.infolist():
            if zi.filename == "pre/dummy_padding.bin":
                continue
            raw_entry = zin.read(zi.filename)
            if zi.filename == "pre/bin/x86_64/init.jbin":
                h38, v5, hc, entries = parse_plpck_dict(raw_entry)
                flags, _, meta, has_null = entries["boot.js"]
                entries["boot.js"] = (flags, boot_patched_blob, meta, has_null)
                raw_entry = build_plpck(h38, v5, hc, entries)
            elif zi.filename == "pre/bin/arm64l/init.jbin":
                h38, v5, hc, entries = parse_plpck_dict(raw_entry)
                minimal = {k: v for k, v in entries.items() if k in ("@gitsha", "cheat.js")}
                h38_arr = bytearray(h38)
                h38_arr[17:21] = len(minimal).to_bytes(4, "little")
                raw_entry = build_plpck(bytes(h38_arr), v5, hc, minimal)
            entries_list.append((zi, raw_entry))

    probe_0 = _assemble_zip(entries_list, pad_len=0)
    pad_needed = target_size - len(probe_0)
    if pad_needed < 0:
        raise RuntimeError(
            f"Base ZIP with 0-byte pad ({len(probe_0)}) exceeds target_size ({target_size})!"
        )
    final_zip = _assemble_zip(entries_list, pad_len=pad_needed)
    if len(final_zip) != target_size:
        raise RuntimeError(f"Size mismatch: {len(final_zip)} != {target_size}")
    return final_zip


def patch_exe_bytes(
    src_bytes: bytes,
    script_name: str = LOADER_SCRIPT_NAME,
) -> bytes:
    """Apply the RES(242, 241) JS boot hook for ``script_name`` in memory.

    ``script_name`` may be ``modloader.js`` (default) or the legacy
    ``speedmod.js`` name used by other tooling. Zero header/text diffs.
    """
    if script_name not in SCRIPT_NAMES:
        raise ValueError(f"Unsupported boot hook script name: {script_name!r}")
    _, res_off, orig_res_size = find_res_242_entry(src_bytes)
    orig_hdr = src_bytes[res_off : res_off + SCBZ_HDR_LEN]
    if orig_hdr[:5] != SCBZ_MAGIC:
        raise RuntimeError(f"Unexpected SCBZ header: {orig_hdr!r}")
    target_zip_size = orig_res_size - SCBZ_HDR_LEN
    if struct.unpack("<I", orig_hdr[5:9])[0] != target_zip_size:
        raise RuntimeError("SCBZ length header does not match resource size")

    orig_zip = xor_5a(src_bytes[res_off + SCBZ_HDR_LEN : res_off + orig_res_size])
    with zipfile.ZipFile(io.BytesIO(orig_zip), "r") as zf:
        init_jbin = zf.read("pre/bin/x86_64/init.jbin")
    _, _, _, init_entries = parse_plpck_dict(init_jbin)
    boot_orig = init_entries["boot.js"][1]
    boot_patched = build_patched_boot_blob_bytes(boot_orig, script_name=script_name)
    new_zip = build_exact_size_patched_zip(orig_zip, boot_patched, target_zip_size)
    enc_payload = SCBZ_MAGIC + struct.pack("<I", len(new_zip)) + xor_5a(new_zip)
    if len(enc_payload) != orig_res_size:
        raise RuntimeError("Encrypted payload length mismatch")

    out_buf = bytearray(src_bytes)
    out_buf[res_off : res_off + orig_res_size] = enc_payload
    return bytes(out_buf)
