# -*- coding: utf-8 -*-
"""Tests for stdlib PE utils, PLPcK container, and Toolkit RES(242,241) patcher."""
from __future__ import annotations

import io
import struct
import unittest
import zipfile

from modloader.pe_utils import PE, checksum16, diff_ranges
from modloader.plpck import build_plpck, parse_plpck_dict
from modloader.toolkit_patch import (
    SCBZ_MAGIC,
    detect_js_hook,
    has_toolkit_hook,
    is_exe_vanilla,
    patch_exe_bytes,
    xor_5a,
)


def _make_fake_boot_blob() -> bytes:
    header = bytearray(32)
    payload = bytearray(2300)
    payload[3:8] = bytes.fromhex("037407b460")
    payload[116:122] = bytes.fromhex("036407710163")
    payload[2030] = 0x76
    payload[2211:2213] = bytes.fromhex("c8ae")
    return bytes(header) + bytes(payload)


def _make_synthetic_pe_with_res(res_payload: bytes) -> bytes:
    # Minimal PE32+ with .text (VA 0x1000) and .rsrc (VA 0x2000)
    header_size = 0x400
    text_raw_off = 0x400
    text_raw_sz = 0x200
    rsrc_va = 0x2000
    rsrc_raw_off = 0x600

    # Build 3-level resource directory (type 242 -> name 241 -> lang 1033)
    # Level 1 dir at 0x00 (24 bytes), Level 2 at 0x18 (24 bytes), Level 3 at 0x30 (24 bytes),
    # DataEntry at 0x48 (16 bytes), Payload at 0x60
    rsrc_hdr_sz = 0x60
    payload_rva = rsrc_va + rsrc_hdr_sz
    rsrc_buf = bytearray(rsrc_hdr_sz + len(res_payload))
    # Level 1: 1 ID entry (242 -> subdir 0x18)
    struct.pack_into("<HH", rsrc_buf, 12, 0, 1)
    struct.pack_into("<II", rsrc_buf, 16, 242, 0x80000000 | 0x18)
    # Level 2: 1 ID entry (241 -> subdir 0x30)
    struct.pack_into("<HH", rsrc_buf, 0x18 + 12, 0, 1)
    struct.pack_into("<II", rsrc_buf, 0x18 + 16, 241, 0x80000000 | 0x30)
    # Level 3: 1 ID entry (1033 -> data entry 0x48)
    struct.pack_into("<HH", rsrc_buf, 0x30 + 12, 0, 1)
    struct.pack_into("<II", rsrc_buf, 0x30 + 16, 1033, 0x48)
    # IMAGE_RESOURCE_DATA_ENTRY
    struct.pack_into("<IIII", rsrc_buf, 0x48, payload_rva, len(res_payload), 0, 0)
    rsrc_buf[rsrc_hdr_sz:] = res_payload

    rsrc_raw_sz = ((len(rsrc_buf) + 0x1FF) // 0x200) * 0x200
    rsrc_buf.extend(b"\x00" * (rsrc_raw_sz - len(rsrc_buf)))

    buf = bytearray(rsrc_raw_off + rsrc_raw_sz)
    buf[0:2] = b"MZ"
    e_lfanew = 0x80
    struct.pack_into("<I", buf, 0x3C, e_lfanew)
    buf[e_lfanew : e_lfanew + 4] = b"PE\x00\x00"
    coff = e_lfanew + 4
    struct.pack_into("<HH", buf, coff, 0x8664, 2)  # AMD64, 2 sections
    struct.pack_into("<H", buf, coff + 16, 0xF0)  # SizeOfOptionalHeader
    opt = coff + 20
    struct.pack_into("<H", buf, opt, 0x20B)       # PE32+
    struct.pack_into("<Q", buf, opt + 24, 0x140000000)
    struct.pack_into("<I", buf, opt + 56, rsrc_va + rsrc_raw_sz)
    struct.pack_into("<I", buf, opt + 60, header_size)
    # Data directory[2] = RESOURCE
    struct.pack_into("<II", buf, opt + 112 + 2 * 8, rsrc_va, len(rsrc_buf))

    sec0 = opt + 0xF0
    buf[sec0 : sec0 + 5] = b".text"
    struct.pack_into("<IIII", buf, sec0 + 8, text_raw_sz, 0x1000, text_raw_sz, text_raw_off)
    sec1 = sec0 + 40
    buf[sec1 : sec1 + 5] = b".rsrc"
    struct.pack_into("<IIII", buf, sec1 + 8, len(rsrc_buf), rsrc_va, rsrc_raw_sz, rsrc_raw_off)

    buf[rsrc_raw_off : rsrc_raw_off + rsrc_raw_sz] = rsrc_buf
    return bytes(buf)


def _make_synthetic_hook_exe() -> bytes:
    hdr38 = b"PLPcK" + b"\x00" * 33
    x64_jbin = build_plpck(
        hdr38,
        b"V1000",
        16,
        {"boot.js": (1, _make_fake_boot_blob(), b"", True)},
    )
    arm_jbin = build_plpck(
        hdr38,
        b"V1000",
        16,
        {
            "@gitsha": (0, b"1234", b"", True),
            "cheat.js": (1, b"c" * 64, b"", True),
            "init.js": (1, b"x" * 16000, b"", True),
        },
    )
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("pre/bin/x86_64/init.jbin", x64_jbin)
        zf.writestr("pre/bin/arm64l/init.jbin", arm_jbin)
    orig_zip = bio.getvalue()
    scbz = SCBZ_MAGIC + struct.pack("<I", len(orig_zip)) + xor_5a(orig_zip)
    return _make_synthetic_pe_with_res(scbz)


class TestModloaderToolkit(unittest.TestCase):
    def test_checksum_and_diff_ranges(self):
        a = b"\x01\x02\x03\x04\x05\x06\x07"
        b = b"\x01\xff\x03\x04\xaa\xbb\x07"
        self.assertEqual(diff_ranges(a, b), [(1, 2), (4, 6)])
        ck = checksum16(a)
        self.assertIsInstance(ck, int)
        self.assertGreater(ck, 0)

    def test_plpck_roundtrip(self):
        hdr = bytearray(b"PLPcK" + b"\x00" * 33)
        ver = b"V1000"
        entries = {
            "boot.js": (1, b"abc123", b"meta", True),
            "@gitsha": (0, b"deadbeef", b"", True),
        }
        blob = build_plpck(bytes(hdr), ver, 16, entries)
        _, _, hc, parsed = parse_plpck_dict(blob)
        self.assertEqual(hc, 16)
        self.assertEqual(parsed["boot.js"][1], b"abc123")
        self.assertEqual(parsed["@gitsha"][1], b"deadbeef")

    def test_toolkit_patch_exact_size_and_isolation(self):
        orig_exe = _make_synthetic_hook_exe()

        pe = PE(orig_exe)
        _, res_off, res_sz = pe.find_resource_entry(242, 241, 1033)
        self.assertGreater(res_sz, 0)
        self.assertTrue(is_exe_vanilla(orig_exe))
        self.assertFalse(has_toolkit_hook(orig_exe))
        self.assertEqual(detect_js_hook(orig_exe), "none")

        patched = patch_exe_bytes(orig_exe)
        self.assertEqual(len(patched), len(orig_exe))
        # Zero bytes changed outside RES(242, 241)
        self.assertEqual(patched[:res_off], orig_exe[:res_off])
        self.assertEqual(patched[res_off + res_sz :], orig_exe[res_off + res_sz :])
        self.assertFalse(is_exe_vanilla(patched))
        self.assertTrue(has_toolkit_hook(patched))
        self.assertEqual(detect_js_hook(patched), "modloader.js")

    def test_toolkit_patch_legacy_script_name(self):
        orig_exe = _make_synthetic_hook_exe()
        patched = patch_exe_bytes(orig_exe, script_name="speedmod.js")
        self.assertEqual(len(patched), len(orig_exe))
        self.assertEqual(detect_js_hook(patched), "speedmod.js")
        self.assertFalse(has_toolkit_hook(patched))
        self.assertFalse(is_exe_vanilla(patched))
        with self.assertRaises(ValueError):
            patch_exe_bytes(orig_exe, script_name="../evil.js")


if __name__ == "__main__":
    unittest.main()
