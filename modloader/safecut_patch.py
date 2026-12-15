# -*- coding: utf-8 -*-
"""Stdlib-only Safecut PE deriver, preflight verifier, and binary patcher."""
from __future__ import annotations

import array
import bisect
import hashlib
import re
import struct
import sys
from collections import defaultdict

from modloader.pe_utils import PE, PEError, checksum16, diff_ranges, entropy

THREAD_APIS = (
    "beginthreadex",
    "_beginthreadex",
    "beginthread",
    "createthread",
    "rtlcreateuserthread",
    "ntcreatethreadex",
)
EVENT_RE = re.compile(rb"uncheetah_[a-z_]{4,24}\0")
SEAM_RE = re.compile(rb"(?:init|cookkie)_uncheetah\0")
PATH_RE = re.compile(rb"\\[A-Za-z0-9_\\.-]{3,40}\.smt\0")
FMT_RE = re.compile(rb"error (?:code: 0x%x|Hcode: %ud)\0")
TOKEN_RE = re.compile(rb"[0-9A-Za-z_]{12,20}\0")
CALL_IAT = re.compile(rb"\xff\x15(.{4})", re.S)
LEA = re.compile(rb"([\x48\x4c][\x8d][\x05\x0d\x15\x1d\x25\x2d\x35\x3d])(.{4})", re.S)
RIP_ALL = re.compile(rb"([\x48\x4c][\x8b\x8d][\x05\x0d\x15\x1d\x25\x2d\x35\x3d])(.{4})", re.S)

RET0_HEX = "31c0c39090"
RET1_HEX = "b001c39090"
NOP6_HEX = "31c090909090"


class DeriveError(RuntimeError):
    pass


class PreflightError(RuntimeError):
    pass


def _need(cond: object, anchor: str, detail: str) -> None:
    if not cond:
        raise DeriveError("%s 断言失败: %s" % (anchor, detail))


class Deriver:
    def __init__(self, fi: bytes):
        self.fi = fi
        self.pe = PE(fi)
        self.ib = self.pe.image_base
        self.t = next((x for x in self.pe.sections if x["n"] == ".text"), None)
        _need(self.t is not None, "A0", "没有 .text 节")
        self.tb, self.tlen = self.t["va"], self.t["rs"]
        self.tc = fi[self.t["rp"] : self.t["rp"] + self.t["rs"]]
        fr = self.pe.functions()
        self.begin = sorted(x[0] for x in fr)
        self.frmap = {x[0]: (x[0], x[1]) for x in fr}
        self.evid: dict = {}

    def func_of(self, rva: int) -> tuple[int, int] | None:
        i = bisect.bisect_right(self.begin, rva) - 1
        if i < 0:
            return None
        lo, hi = self.frmap[self.begin[i]]
        return (lo, hi) if lo <= rva < hi else None

    def strings(self) -> dict[str, list[tuple[int, str]]]:
        out: dict[str, list[tuple[int, str]]] = defaultdict(list)
        for x in self.pe.sections:
            if x["n"] not in (".rdata", ".data"):
                continue
            seg = self.fi[x["rp"] : x["rp"] + x["rs"]]
            base = x["va"]
            for rx, tag in (
                (EVENT_RE, "event"),
                (SEAM_RE, "seam"),
                (PATH_RE, "path"),
                (FMT_RE, "fmt"),
            ):
                for m in rx.finditer(seg):
                    out[tag].append(
                        (base + m.start(), seg[m.start() : m.end() - 1].decode("latin1"))
                    )

        win = [(rva - 0x80, rva + 0x80) for rva, _txt in out["path"]]
        for x in self.pe.sections:
            if x["n"] not in (".rdata", ".data"):
                continue
            seg = self.fi[x["rp"] : x["rp"] + x["rs"]]
            for m in TOKEN_RE.finditer(seg):
                r = x["va"] + m.start()
                if any(a <= r < b for a, b in win):
                    out["token"].append(
                        (r, seg[m.start() : m.end() - 1].decode("latin1"))
                    )
        return out

    def rip_index(self) -> dict[int, list[int]]:
        idx: dict[int, list[int]] = defaultdict(list)
        for m in RIP_ALL.finditer(self.tc):
            off = m.start()
            idx[self.tb + off + 7 + struct.unpack("<i", m.group(2))[0]].append(
                self.tb + off
            )
        self.rip = idx
        return idx

    def iat_names(self) -> dict[int, str]:
        irva, _isz = self.pe.dir(1)
        out: dict[int, str] = {}
        if not irva:
            return out
        p = self.pe.r2o(irva)
        while True:
            of, _ts, _fc, name, ft = struct.unpack_from("<IIIII", self.fi, p)
            if name == 0 and ft == 0 and of == 0:
                break
            dn = (
                self.fi[self.pe.r2o(name) : self.pe.r2o(name) + 60]
                .split(b"\0")[0]
                .decode("latin1")
            )
            q = self.pe.r2o(ft)
            i = 0
            while True:
                th = struct.unpack_from("<Q", self.fi, q + i * 8)[0]
                if th == 0:
                    break
                if not (th >> 63):
                    so = self.pe.r2o(th & 0x3FFFFFFFF)
                    fn = (
                        self.fi[so + 2 : so + 62].split(b"\0")[0].decode("latin1")
                        if so is not None
                        else ""
                    )
                    out[ft + i * 8] = "%s!%s" % (dn, fn)
                i += 1
            p += 20
        return out

    def dispatchers(self, s: dict) -> dict[str, set[int]]:
        d: dict[int, set[int]] = defaultdict(set)
        for x in self.pe.sections:
            if x["n"] not in (".rdata", ".data"):
                continue
            seg = self.fi[x["rp"] : x["rp"] + x["rs"]]
            for i in range(0, len(seg) - 8, 8):
                v = struct.unpack_from("<Q", seg, i)[0] - self.ib
                f = self.func_of(v)
                if f and f[0] == v and self.tb <= v < self.tb + self.tlen:
                    d[v].add(x["va"] + i)
        self.ptr_referred = d
        n_ev = len({t for _, t in s["event"]})
        self.evid["events"] = n_ev
        self.evid["data_ptr_referred_text_funcs"] = len(d)
        return dict(sorted(((hex(k), v) for k, v in d.items())))

    def dispatchers_near_body(self, body: int, s: dict) -> dict[str, int]:
        from math import gcd

        near = [
            v for v in self.ptr_referred if 0 < abs(v - body) < 0x2000 and v != body
        ]
        _need(near, "B 派发器", "线程体 %#x 邻域内没有可当派发槽的函数" % body)
        shares: dict[int, set[int]] = defaultdict(set)
        for v in near:
            lo, hi = self.frmap[v]
            off = self.pe.r2o(lo)
            seg = self.fi[off : off + min(hi - lo, 0x2000)]
            for m in RIP_ALL.finditer(seg):
                t = lo + m.start() + 7 + struct.unpack("<i", m.group(2))[0]
                sv = self.pe.sect_of(t)
                if sv and sv["n"] in (".data", ".rdata"):
                    shares[t].add(v)
        n_ev = len({t for _, t in s["event"]})
        survivors = []
        for g, fs in sorted(shares.items()):
            if len(fs) != n_ev or not all(f in near for f in fs):
                continue
            slots = sorted({p for f in fs for p in self.ptr_referred.get(f, set())})
            if len(slots) != n_ev:
                continue
            G = 0
            for a0, b0 in zip(slots, slots[1:]):
                d0 = b0 - a0
                G = gcd(G, d0) if G else d0
            if G > 8 and G % 8 == 0:
                survivors.append((g, fs, slots, G))
        _need(
            len(survivors) == 1,
            "B 派发器",
            "共享全局且槽位等距的候选组有 %d 个" % len(survivors),
        )
        g, fs, slots, G = survivors[0]
        self.shared = (g, G, slots)
        self.evid["dispatchers"] = dict(
            shared_global=hex(g),
            group_stride=hex(G),
            event_names=n_ev,
            funcs=sorted(hex(x) for x in fs),
            slots=[hex(x) for x in slots],
        )
        return {("slot%d" % i): v for i, v in enumerate(sorted(fs))}

    def thread_body(self, s: dict) -> int:
        cand: dict[str, set[int]] = defaultdict(set)
        for tag in ("path", "token"):
            for rva, txt in s[tag]:
                for x in self.rip.get(rva, []):
                    f = self.func_of(x)
                    if f:
                        cand[tag + ":" + txt].add(f[0])
        vote: dict[int, set[str]] = defaultdict(set)
        for k, fs in cand.items():
            for f in fs:
                vote[f].add(k)
        good = {f: ks for f, ks in vote.items() if len(ks) >= 2}
        _need(
            len(good) == 1,
            "C 线程体",
            "引用≥2 条锚串的函数有 %d 个" % len(good),
        )
        f = list(good)[0]
        self.evid["thread_body"] = dict(
            rva=hex(f),
            refs=sorted(good[f]),
            bounds=hex(self.frmap[f][0]) + ".." + hex(self.frmap[f][1]),
        )
        return f

    def spawn_site(self, body: int) -> int:
        iat = self.iat_names()
        sites = []
        for m in CALL_IAT.finditer(self.tc):
            off = m.start()
            slot = self.tb + off + 6 + struct.unpack("<i", m.group(1))[0]
            nm = iat.get(slot, "")
            if not nm:
                continue
            low = nm.lower()
            if not any(a in low for a in THREAD_APIS):
                continue
            back = self.tc[max(0, off - 0x80) : off + 6]
            bstart = max(0, off - 0x80)
            tgt = []
            for mm in LEA.finditer(back):
                so = bstart + mm.start()
                tgt.append(self.tb + so + 7 + struct.unpack("<i", mm.group(2))[0])
            if body in tgt:
                sites.append((self.tb + off, slot, nm))
        uniq = sorted({s[0] for s in sites})
        _need(
            len(uniq) == 1,
            "D spawn 站点",
            "把线程体当参数的创建站点有 %d 处" % len(uniq),
        )
        st, slot, nm = sites[0]
        self.evid["spawn"] = dict(
            site=hex(st),
            iat=hex(slot),
            api=nm,
            bytes=self.fi[self.pe.r2o(st) : self.pe.r2o(st) + 6].hex(),
        )
        return st

    def blob(self) -> tuple[int, int]:
        best: tuple[int, int, int] | None = None
        ib = self.ib
        for x in self.pe.sections:
            if not x["rs"]:
                continue
            seg = self.fi[x["rp"] : x["rp"] + x["rs"]]
            n = len(seg) // 8
            if n < 13:
                continue
            q = array.array("Q")
            q.frombytes(memoryview(seg)[: n * 8])
            if sys.byteorder != "little":
                q.byteswap()
            vals = [v - ib for v in q]
            limit = n - 1
            for D in (0x20000, 0x10000, 0x40000, 0x80000):
                for sgn in (D, -D):
                    i = 0
                    while i < limit:
                        if vals[i] - vals[i + 1] == sgn:
                            s0 = i
                            k = 1
                            while i + 1 < limit and (vals[i + 1] - vals[i + 2] == sgn):
                                i += 1
                                k += 1
                            if k >= 12 and (best is None or k > best[0]):
                                best = (k, x["va"] + s0 * 8, D)
                        i += 1
        _need(
            best is not None,
            "E 解密单元表",
            "没有任何节里有 ≥13 项的等差指针数组（步长候选 0x20000/0x10000/0x40000/0x80000）",
        )
        k, arva, D = best
        vals = [
            struct.unpack_from("<Q", self.fi, self.pe.r2o(arva) + 8 * i)[0] - self.ib
            for i in range(k + 1)
        ]
        chain_lo = min(vals)
        lo, hi = min(vals), max(vals)

        rl0 = self.pe.reloc_targets()
        for back in range(1, 5):
            try:
                v = (
                    struct.unpack_from("<Q", self.fi, self.pe.r2o(arva - back * 8))[0]
                    - self.ib
                )
            except Exception:
                break
            if chain_lo - D < v < chain_lo:
                lo = min(lo, v)
        slot_in_reloc = sum(1 for i in range(k + 1) if (arva + i * 8) in rl0)
        _need(
            self.tb <= lo < hi <= self.tb + self.tlen,
            "E blob 位置",
            "数组 %#x 的值 %#x..%#x 不在 .text 内" % (arva, lo, hi),
        )
        e = entropy(self.fi[self.pe.r2o(lo) : self.pe.r2o(hi)])
        _need(e > 7.0, "E blob 高熵", "区间 %#x..%#x 熵只有 %.3f" % (lo, hi, e))
        self.evid["blob"] = dict(
            lo=hex(lo),
            hi=hex(hi),
            bytes=hi - lo,
            stride=hex(D),
            units=k + 1,
            array_rva=hex(arva),
            entropy=round(e, 4),
            slots_in_reloc="%d/%d" % (slot_in_reloc, k + 1),
        )
        return lo, hi

    def scrub_strings(self, s: dict, body: int) -> list[int]:
        out = []
        for tag in ("path", "token"):
            for rva, _txt in s[tag]:
                if any(
                    self.func_of(x) and self.func_of(x)[0] == body
                    for x in self.rip.get(rva, [])
                ):
                    out.append(rva)
        _need(len(out) >= 2, "F 抹串目标", "线程体引用的磁盘/串锚只有 %d 条" % len(out))
        self.evid["strings"] = [hex(x) for x in sorted(out)]
        return sorted(out)

    def table(self, disp: dict[str, int]) -> int:
        from math import gcd

        slots = sorted({p for v in disp.values() for p in self.ptr_referred.get(v, set())})
        _need(
            len(slots) == len(disp),
            "G 派发表",
            "每个派发器应在数据段恰有一个指针槽，实得 %s" % [hex(x) for x in slots],
        )
        diffs = [b - a for a, b in zip(slots, slots[1:])]
        G = 0
        for d0 in diffs:
            G = gcd(G, d0) if G else d0
        _need(G >= 16 and G % 8 == 0, "G 派发表", "指针槽 gcd=%s 不像表步长" % hex(G))
        good = []
        for j in range(1, G // 8):
            A = slots[0] - j * 8
            ok = True
            try:
                for g in range(len(disp)):
                    s0 = (
                        struct.unpack_from("<Q", self.fi, self.pe.r2o(A + g * G))[0]
                        - self.ib
                    )
                    if self.pe.sect_of(s0) is None or self.pe.sect_of(s0)["n"] not in (
                        ".rdata",
                        ".data",
                    ):
                        ok = False
                        break
                    for k in range(1, G // 8):
                        v = (
                            struct.unpack_from(
                                "<Q", self.fi, self.pe.r2o(A + g * G + k * 8)
                            )[0]
                            - self.ib
                        )
                        if (
                            self.pe.sect_of(v) is None
                            or self.pe.sect_of(v)["n"] != ".text"
                        ):
                            ok = False
                            break
                    if not ok:
                        break
            except Exception:
                ok = False
            if ok:
                good.append((A, j))
        _need(
            len(good) == 1,
            "G 派发表",
            "形状成立的表起点有 %d 个" % len(good),
        )
        A, j = good[0]
        self.evid["table"] = dict(
            rva=hex(A),
            group_stride=hex(G),
            dispatcher_slot_index=j,
            slots=[hex(x) for x in slots],
        )
        return A

    def controls(self, body: int, disp: dict[str, int], tbl: int, blobs: tuple[int, int]) -> list[int]:
        keep = {body} | set(disp.values())
        fr = self.pe.functions()
        near = [
            b
            for b, _e, _u in fr
            if any(abs(b - k) < 0x4000 for k in keep) and b not in keep
        ]
        out = []
        for b in near:
            if blobs[0] <= b < blobs[1]:
                continue
            refs = set()
            for m in LEA.finditer(self.fi[self.pe.r2o(b) : self.pe.r2o(b) + 512]):
                t = b + m.start() + 7 + struct.unpack("<i", m.group(2))[0]
                refs.add(t)
            if any(t in keep for t in refs):
                continue
            out.append(b)
        _need(len(out) >= 3, "H 对照组", "同窗口内无关函数只有 %d 个" % len(out))
        self.evid["controls"] = [hex(x) for x in out[:4]]
        return out[:4]

    def run(self) -> dict:
        s = self.strings()
        _need(
            len(s["event"]) >= 2,
            "A 字符串锚",
            "事件名命中=%d  seam=%d path=%d token=%d"
            % (len(s["event"]), len(s["seam"]), len(s["path"]), len(s["token"])),
        )
        self.rip_index()
        self.dispatchers(s)
        body = self.thread_body(s)
        disp = self.dispatchers_near_body(body, s)
        site = self.spawn_site(body)
        blobs = self.blob()
        strs = self.scrub_strings(s, body)
        tbl = self.table(disp)
        ctrl = self.controls(body, disp, tbl, blobs)
        return dict(
            strings=s,
            disp=disp,
            body=body,
            site=site,
            blob=blobs,
            strs=strs,
            table=tbl,
            ctrl=ctrl,
            evidence=self.evid,
        )


def _emit_profile(dv: Deriver, r: dict, pid: str = "auto") -> dict:
    body, site, disp = r["body"], r["site"], r["disp"]
    ents = [
        dict(
            id="T1_thread_loader",
            rva=body,
            n=5,
            orig=dv.fi[dv.pe.r2o(body) : dv.pe.r2o(body) + 5],
            new=bytes.fromhex(RET0_HEX),
            tier=1,
        ),
        dict(
            id="T2_spawn_site",
            rva=site,
            n=6,
            orig=dv.fi[dv.pe.r2o(site) : dv.pe.r2o(site) + 6],
            new=bytes.fromhex(NOP6_HEX),
            tier=1,
        ),
    ]
    for i, v in enumerate(sorted(disp.values())):
        ents.append(
            dict(
                id="T%d_disp" % (3 + i),
                rva=v,
                n=5,
                orig=dv.fi[dv.pe.r2o(v) : dv.pe.r2o(v) + 5],
                new=bytes.fromhex(RET1_HEX),
                tier=1,
            )
        )
    bds = [
        dict(
            lo=x,
            hi=dv.frmap[x][1],
            head=bytes.fromhex(RET0_HEX if x == body else RET1_HEX),
            min_tier=2,
        )
        for x in sorted([body] + list(disp.values()))
    ]
    return dict(
        id=pid,
        sha256=hashlib.sha256(dv.fi).hexdigest(),
        ents=ents,
        bds=bds,
        blob=r["blob"],
        strs=r["strs"],
        ck_candidates=["whole_file", "trunc_at_cert_rva"],
    )


def derive_profile(exe_bytes: bytes) -> dict:
    dv = Deriver(exe_bytes)
    res = dv.run()
    return _emit_profile(dv, res)


def _classify_jump_candidates(fi: bytes, pe: PE, cand: list) -> tuple[list, list]:
    try:
        from capstone import CS_ARCH_X86, CS_MODE_64, Cs

        md = Cs(CS_ARCH_X86, CS_MODE_64)
    except ImportError:
        md = None
    fr = pe.functions()
    begins = sorted(x[0] for x in fr)
    frmap = {x[0]: (x[0], x[1]) for x in fr}
    cache = {}
    real, fp = [], []
    for frm, tgt, b in cand:
        i = bisect.bisect_right(begins, frm) - 1
        f = frmap[begins[i]] if i >= 0 else None
        ins = None
        if md is not None and f and f[0] <= frm < f[1]:
            if f[0] not in cache:
                off = pe.r2o(f[0])
                cache[f[0]] = {
                    x2.address: x2 for x2 in md.disasm(fi[off : off + (f[1] - f[0])], f[0])
                }
            ins = cache[f[0]].get(frm)
        if ins is not None or md is None or f is None:
            real.append((hex(frm), hex(tgt)))
        else:
            fp.append(dict(frm=hex(frm), tgt=hex(tgt), body=hex(b["lo"])))
    return real, fp


def checksum_candidates(fi: bytes, pe: PE) -> dict:
    stored = struct.unpack_from("<I", fi, pe.checksum_off)[0]
    probe = bytearray(fi)
    struct.pack_into("<I", probe, pe.checksum_off, 0)
    crva, csz = pe.cert()
    out = {"stored": stored, "whole_file": checksum16(bytes(probe))}
    if crva:
        out["trunc_at_cert_rva"] = checksum16(bytes(probe)[:crva])
        try:
            cof = pe.r2o(crva)
        except PEError:
            cof = None
        if cof is not None and csz:
            merged = bytes(probe[:cof]) + bytes(probe[cof + csz :])
            out["excl_cert_region"] = checksum16(merged)
    return out


def preflight(fi: bytes, pe: PE, prof: dict) -> dict:
    for e in prof["ents"]:
        off = pe.r2o(e["rva"])
        cur = fi[off : off + e["n"]]
        if cur != e["orig"]:
            raise PreflightError(
                "点位 %s 非原样: 现场 %s 期望 %s" % (e["id"], cur.hex(), e["orig"].hex())
            )
    fr = pe.functions()
    for b in prof["bds"]:
        if not any(x[0] == b["lo"] and x[1] == b["hi"] for x in fr):
            raise PreflightError("函数体 %#x..%#x 与 .pdata 边界不符" % (b["lo"], b["hi"]))
    ckd = checksum_candidates(fi, pe)
    hit = [k for k in prof["ck_candidates"] if ckd.get(k) == ckd["stored"]]
    return dict(ckd=ckd, ck_write=bool(hit), ck_hit=hit)


def build_patched_bytes(fi: bytes, pe: PE, prof: dict, tier: int, ck_write: bool = False) -> tuple[bytes, list]:
    buf = bytearray(fi)
    writes: list[tuple[int, int, bytes]] = []
    for e in prof["ents"]:
        if e["tier"] > tier:
            continue
        off = pe.r2o(e["rva"])
        buf[off : off + e["n"]] = e["new"]
        writes.append((off, off + e["n"], e["new"]))
    for b in prof["bds"]:
        if tier < b.get("min_tier", 2):
            continue
        off = pe.r2o(b["lo"])
        ln = b["hi"] - b["lo"]
        fill = b["head"] + b"\xcc" * (ln - len(b["head"]))
        buf[off : off + ln] = fill
        writes.append((off, off + ln, fill))
    if tier >= 3:
        off = pe.r2o(prof["blob"][0])
        ln = prof["blob"][1] - prof["blob"][0]
        buf[off : off + ln] = b"\x00" * ln
        writes.append((off, off + ln, b"\x00" * ln))
    if tier >= 4:
        for r in prof["strs"]:
            off = pe.r2o(r)
            ln = len(fi[off : off + 96].split(b"\0")[0])
            buf[off : off + ln] = b"\x00" * ln
            writes.append((off, off + ln, b"\x00" * ln))
    if ck_write and writes:
        struct.pack_into("<I", buf, pe.checksum_off, 0)
        new_ck = checksum16(bytes(buf))
        struct.pack_into("<I", buf, pe.checksum_off, new_ck)
        writes.append((pe.checksum_off, pe.checksum_off + 4, new_ck.to_bytes(4, "little")))
    return bytes(buf), writes


def patch_exe_bytes(exe_bytes: bytes, tier: int = 4) -> tuple[bytes, dict]:
    """Derive Safecut profile, run preflight, and apply patch up to ``tier`` in memory."""
    tier = max(1, min(4, int(tier)))
    pe = PE(exe_bytes)
    prof = derive_profile(exe_bytes)
    pre = preflight(exe_bytes, pe, prof)
    out_bytes, writes = build_patched_bytes(
        exe_bytes, pe, prof, tier=tier, ck_write=pre["ck_write"]
    )
    meta = {
        "tier": tier,
        "writes": len(writes),
        "ck_write": pre["ck_write"],
        "blob_bytes": prof["blob"][1] - prof["blob"][0],
    }
    return out_bytes, meta


def is_safecut_applied(cur_bytes: bytes, orig_bytes: bytes | None = None) -> bool:
    """Detect whether Safecut native patch is active on ``cur_bytes``."""
    try:
        pe_cur = PE(cur_bytes)
    except PEError:
        return False

    if orig_bytes is not None and len(orig_bytes) == len(cur_bytes):
        try:
            pe_orig = PE(orig_bytes)
            t_cur = next((x for x in pe_cur.sections if x["n"] == ".text"), None)
            t_orig = next((x for x in pe_orig.sections if x["n"] == ".text"), None)
            if t_cur and t_orig and t_cur["rp"] == t_orig["rp"] and t_cur["rs"] == t_orig["rs"]:
                return bool(
                    diff_ranges(
                        cur_bytes[t_cur["rp"] : t_cur["rp"] + t_cur["rs"]],
                        orig_bytes[t_orig["rp"] : t_orig["rp"] + t_orig["rs"]],
                    )
                )
        except PEError:
            pass

    # Heuristic fallback when no vanilla reference is available
    try:
        dv = Deriver(cur_bytes)
        s = dv.strings()
        if len(s["event"]) >= 2 and not s["path"] and not s["token"]:
            return True
        if len(s["event"]) >= 2:
            dv.rip_index()
            body = dv.thread_body(s)
            off = pe_cur.r2o(body)
            if cur_bytes[off : off + 5] == bytes.fromhex(RET0_HEX):
                return True
    except Exception:
        pass
    return False
