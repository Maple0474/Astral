# -*- coding: utf-8 -*-
"""PLPcK container parsing and rebuilding for Chaos Zero Nightmare (.jbin / .pack)."""
from __future__ import annotations

import struct


def cdbm_hash(key_bytes: bytes) -> int:
    h = 0
    for b in key_bytes:
        ch = b + 32 if 65 <= b <= 90 else b
        h = (ch + 43 * h) & 0xFFFFFFFF
    return h


def read_u40_le(data: bytes | bytearray, offset: int) -> int:
    hi = data[offset]
    lo = struct.unpack_from("<I", data, offset + 1)[0]
    return lo | (hi << 32)


def write_u40_le(buf: bytearray, offset: int, val: int) -> None:
    buf[offset] = (val >> 32) & 0xFF
    struct.pack_into("<I", buf, offset + 1, val & 0xFFFFFFFF)


def parse_plpck_dict(
    data: bytes,
) -> tuple[bytes, bytes, int, dict[str, tuple[int, bytes, bytes, bool]]]:
    """Parse PLPcK into (header_38, ver_5, hash_count, entries_dict)."""
    if data[:5] != b"PLPcK":
        raise ValueError(f"Unexpected PLPcK magic: {data[:5]!r}")
    hash_count = struct.unpack_from("<I", data, 21)[0]
    table_base = read_u40_le(data, 25)
    header_38 = data[:38]
    ver_5 = data[table_base : table_base + 5]
    ht_start = table_base + 5

    entries: dict[str, tuple[int, bytes, bytes, bool]] = {}
    seen: set[int] = set()
    for bucket in range(hash_count):
        chain = read_u40_le(data, ht_start + bucket * 5)
        while chain > 0 and chain + 15 <= len(data) and chain not in seen:
            seen.add(chain)
            data_size = struct.unpack_from("<I", data, chain)[0]
            flags = data[chain + 4]
            key_len = data[chain + 5]
            val_size = struct.unpack_from("<I", data, chain + 6)[0]
            next_off = read_u40_le(data, chain + 10)
            if data_size == 0 or key_len == 0:
                break
            raw_key = data[chain + 15 : chain + 15 + key_len]
            has_null = raw_key.endswith(b"\x00")
            key_str = raw_key.rstrip(b"\x00").decode("utf-8", errors="replace")
            val_off = chain + 15 + key_len
            val_end = val_off + val_size
            payload_end = chain + data_size
            entries[key_str] = (
                flags,
                data[val_off:val_end],
                data[val_end:payload_end],
                has_null,
            )
            if next_off == 0 or next_off == chain:
                break
            chain = next_off

    return header_38, ver_5, hash_count, entries


def build_plpck(
    header_38: bytes,
    ver_5: bytes,
    hash_count: int,
    entries: dict[str, tuple[int, bytes, bytes, bool]],
) -> bytes:
    """Rebuild PLPcK container from parsed components."""
    out = bytearray()
    hdr = bytearray(header_38)
    write_u40_le(hdr, 25, 38)
    struct.pack_into("<I", hdr, 21, hash_count)
    out.extend(hdr)
    out.extend(ver_5)
    ht_start = len(out)
    out.extend(b"\x00" * (hash_count * 5))

    buckets: dict[int, list[int]] = {}
    chunk_next_locs: dict[int, int] = {}

    for key_str, (flags, val_bytes, meta_bytes, has_null) in entries.items():
        raw_key = key_str.encode("utf-8") + (b"\x00" if has_null else b"")
        bucket = cdbm_hash(key_str.encode("utf-8")) % hash_count
        chunk_off = len(out)
        data_size = 15 + len(raw_key) + len(val_bytes) + len(meta_bytes)
        hdr15 = bytearray(15)
        struct.pack_into("<I", hdr15, 0, data_size)
        hdr15[4] = flags
        hdr15[5] = len(raw_key)
        struct.pack_into("<I", hdr15, 6, len(val_bytes))
        write_u40_le(hdr15, 10, 0)
        out.extend(hdr15)
        out.extend(raw_key)
        out.extend(val_bytes)
        out.extend(meta_bytes)

        buckets.setdefault(bucket, []).append(chunk_off)
        chunk_next_locs[chunk_off] = chunk_off + 10

    for bucket, offs in buckets.items():
        write_u40_le(out, ht_start + bucket * 5, offs[0])
        for i in range(len(offs) - 1):
            write_u40_le(out, chunk_next_locs[offs[i]], offs[i + 1])

    return bytes(out)
