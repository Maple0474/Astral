# -*- coding: utf-8 -*-
"""Stdlib-only PE32+ parser, resource walker, checksum, entropy, and diff helpers."""
from __future__ import annotations

import array
import math
import re
import struct
import sys
from collections import Counter

DIR = [
    "export", "import", "resource", "exception", "cert", "basereloc", "debug", "arch",
    "globalptr", "tls", "loadcfg", "boundimp", "iat", "delayimp", "clr", "reserved",
]

RIP_PAT = re.compile(rb"([\x48\x4c][\x8b\x8d][\x05\x0d\x15\x1d\x25\x2d\x35\x3d])(.{4})", re.S)


class PEError(RuntimeError):
    pass


class PE:
    def __init__(self, buf: bytes | bytearray | memoryview):
        self.b = bytes(buf) if isinstance(buf, memoryview) else buf
        if len(self.b) < 0x40:
            raise PEError("文件过小，不是有效 PE")
        elf = struct.unpack_from("<I", self.b, 0x3C)[0]
        if elf + 24 > len(self.b) or self.b[elf : elf + 4] != b"PE\x00\x00":
            raise PEError("e_lfanew %#x 处没有 PE 头" % elf)
        co = elf + 4
        self.machine = struct.unpack_from("<H", self.b, co)[0]
        ns = struct.unpack_from("<H", self.b, co + 2)[0]
        self.oz = struct.unpack_from("<H", self.b, co + 16)[0]
        o = co + 20
        magic = struct.unpack_from("<H", self.b, o)[0]
        if magic != 0x20B:
            raise PEError("不是 PE32+（魔法 %s），本工具只处理 x64" % hex(magic))
        self.o = o
        self.opt_size = o + self.oz
        self.sections: list[dict] = []
        for i in range(ns):
            q = self.opt_size + i * 40
            vs, va, rs, rp = struct.unpack_from("<IIII", self.b, q + 8)
            self.sections.append(
                dict(
                    n=bytes(self.b[q : q + 8]).rstrip(b"\0").decode("latin1"),
                    vs=vs,
                    va=va,
                    rs=rs,
                    rp=rp,
                )
            )
        self.dd = o + 112
        self.checksum_off = o + 64
        self.image_base = struct.unpack_from("<Q", self.b, o + 24)[0]
        self.sizeof_image = struct.unpack_from("<I", self.b, o + 56)[0]
        self.sizeof_headers = struct.unpack_from("<I", self.b, o + 60)[0]
        self.dllchars = struct.unpack_from("<H", self.b, o + 70)[0]
        self.entry = struct.unpack_from("<I", self.b, o + 16)[0]

    def dir(self, i: int) -> tuple[int, int]:
        return struct.unpack_from("<II", self.b, self.dd + i * 8)

    def sect_of(self, rva: int) -> dict | None:
        for x in self.sections:
            if x["va"] <= rva < x["va"] + max(x["vs"], x["rs"]):
                return x
        return None

    def r2o(self, rva: int) -> int:
        x = self.sect_of(rva)
        if x is None:
            raise PEError("RVA %#x 不落任何节" % rva)
        return x["rp"] + (rva - x["va"])

    def o2r(self, off: int) -> int:
        for x in self.sections:
            if x["rp"] <= off < x["rp"] + x["rs"]:
                return x["va"] + (off - x["rp"])
        raise PEError("文件偏移 %#x 不落任何节" % off)

    def functions(self) -> list[tuple[int, int, int]]:
        rva, sz = self.dir(3)
        if not rva:
            return []
        p = self.r2o(rva)
        out = []
        for i in range(sz // 12):
            a, b, u = struct.unpack_from("<III", self.b, p + i * 12)
            if 0 < a < b:
                out.append((a, b, u))
        return sorted(out)

    def reloc_targets(self) -> set[int]:
        rva, sz = self.dir(5)
        if not rva:
            return set()
        p = self.r2o(rva)
        out: set[int] = set()
        off, end = p, p + sz
        while off + 8 <= end:
            page, tot = struct.unpack_from("<II", self.b, off)
            if not tot:
                break
            for j in range((tot - 8) // 2):
                e16 = struct.unpack_from("<H", self.b, off + 8 + j * 2)[0]
                if e16 >> 12 in (5, 10):
                    out.add(page + (e16 & 0xFFF))
            off += tot
        return out

    def cert(self) -> tuple[int, int]:
        return self.dir(4)

    def find_resource_entry(
        self,
        type_id: int,
        name_id: int,
        lang_id: int | None = 1033,
    ) -> tuple[int, int, int]:
        """Locate PE resource (type_id, name_id, lang_id) -> (data_entry_off, file_off, size)."""
        rva, _sz = self.dir(2)
        if not rva:
            raise PEError("PE 没有资源表 (IMAGE_DIRECTORY_ENTRY_RESOURCE)")
        root_off = self.r2o(rva)

        def _iter_dir(dir_off: int):
            if dir_off + 16 > len(self.b):
                return
            n_named, n_id = struct.unpack_from("<HH", self.b, dir_off + 12)
            total = n_named + n_id
            for idx in range(total):
                eo = dir_off + 16 + idx * 8
                if eo + 8 > len(self.b):
                    break
                ident, off_to_data = struct.unpack_from("<II", self.b, eo)
                yield ident, off_to_data

        for t_ident, t_off in _iter_dir(root_off):
            if (t_ident & 0x80000000) or t_ident != type_id or not (t_off & 0x80000000):
                continue
            name_dir_off = root_off + (t_off & 0x7FFFFFFF)
            for n_ident, n_off in _iter_dir(name_dir_off):
                if (n_ident & 0x80000000) or n_ident != name_id or not (n_off & 0x80000000):
                    continue
                lang_dir_off = root_off + (n_off & 0x7FFFFFFF)
                for l_ident, l_off in _iter_dir(lang_dir_off):
                    if l_off & 0x80000000:
                        continue
                    if lang_id is not None and not (l_ident & 0x80000000) and l_ident != lang_id:
                        continue
                    data_entry_off = root_off + l_off
                    data_rva, data_size, _cp, _res = struct.unpack_from(
                        "<IIII", self.b, data_entry_off
                    )
                    return data_entry_off, self.r2o(data_rva), data_size
                if lang_id is not None:
                    # Fallback to first language entry if exact lang_id wasn't present
                    for _l_ident, l_off in _iter_dir(lang_dir_off):
                        if not (l_off & 0x80000000):
                            data_entry_off = root_off + l_off
                            data_rva, data_size, _cp, _res = struct.unpack_from(
                                "<IIII", self.b, data_entry_off
                            )
                            return data_entry_off, self.r2o(data_rva), data_size

        raise PEError(f"Resource ({type_id}, {name_id}, {lang_id}) not found in PE")


def checksum16(buf: bytes | bytearray) -> int:
    """Compute Windows PE CheckSum in pure stdlib."""
    n = len(buf)
    even_len = n & ~1
    words = array.array("H")
    words.frombytes(memoryview(buf)[:even_len])
    if sys.byteorder != "little":
        words.byteswap()
    s = sum(words)
    if n & 1:
        s += buf[-1]
    s = (s & 0xFFFF) + (s >> 16)
    s = (s + (s >> 16)) & 0xFFFF
    return (s + n) & 0xFFFFFFFF


def diff_ranges(a: bytes | bytearray, b: bytes | bytearray) -> list[tuple[int, int]]:
    """Return contiguous byte ranges [(start, end), ...] where ``a`` and ``b`` differ."""
    if len(a) != len(b):
        raise PEError("长度不等 %d/%d" % (len(a), len(b)))
    n = len(a)
    if n == 0 or a == b:
        return []
    mv_a = memoryview(a)
    mv_b = memoryview(b)
    out: list[tuple[int, int]] = []
    cur_start: int | None = None
    blk = 65536
    for base in range(0, n, blk):
        end = min(n, base + blk)
        if mv_a[base:end] == mv_b[base:end]:
            if cur_start is not None:
                out.append((cur_start, base))
                cur_start = None
            continue
        for i in range(base, end):
            if mv_a[i] != mv_b[i]:
                if cur_start is None:
                    cur_start = i
            elif cur_start is not None:
                out.append((cur_start, i))
                cur_start = None
    if cur_start is not None:
        out.append((cur_start, n))
    return out


def entropy(d: bytes | bytearray) -> float:
    c = Counter(d)
    n = len(d) or 1
    return -sum(v / n * math.log2(v / n) for v in c.values())


def rip_targets(buf: bytes | bytearray, base_rva: int, lo_off: int, hi_off: int) -> list[tuple[int, int]]:
    out = []
    seg = buf[lo_off:hi_off]
    for m in RIP_PAT.finditer(seg):
        off = lo_off + m.start()
        out.append((off, base_rva + off + 7 + struct.unpack("<i", m.group(2))[0]))
    return out
