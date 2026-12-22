from __future__ import annotations

import gzip
import hashlib
import json
import os
import sqlite3
import struct
import sys
import zlib
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import zstandard

from loaders import chromium_cache as cache
from loaders import claude_desktop as desktop
from loaders._shared_cache_file import read_bounded, read_range

NOW = 2_000_000_000.0
URL = b"https://claude.ai/api/organizations/org-a/usage"


@dataclass
class Response:
    fetched: float = NOW
    url: bytes = URL
    encoding: str = "zstd"
    dirty: int = 0
    state: int = 0
    active: bool = True
    status: int = 200
    payload: Any = None


def _block_file(file: int, size: int, blocks: int) -> bytearray:
    raw = bytearray(8192 + size * blocks)
    struct.pack_into("<IIHHi", raw, 0, 0xC104CAC3, 0x20000, file, 0, size)
    return raw


def _address(kind: int, file: int, block: int) -> int:
    return 0x80000000 | kind << 28 | file << 16 | block


def _cache(path: Path, *responses: Response) -> None:
    path.mkdir(parents=True, exist_ok=True)
    index = bytearray(368 + 64 * 4)
    struct.pack_into("<II", index, 0, 0xC103CAC3, 0x30000)
    struct.pack_into("<i", index, 28, 64)
    entries = _block_file(1, 256, len(responses))
    headers = _block_file(2, 1024, len(responses))
    rankings = _block_file(0, 36, len(responses))
    for i, response in enumerate(responses):
        body, metadata = _streams(response)
        headers[8192 + i * 1024 : 8192 + i * 1024 + len(metadata)] = metadata
        offset = 8192 + i * 256
        key = b"1/0/" + response.url
        assert len(key) < 160
        struct.pack_into(
            "<IIIiiiQ", entries, offset, i + 1, 0, _address(1, 0, i), 0, 0, response.state, 1
        )
        struct.pack_into("<iI", entries, offset + 32, len(key), 0)
        struct.pack_into("<4i", entries, offset + 40, len(metadata), len(body), 0, 0)
        struct.pack_into("<4I", entries, offset + 56, _address(3, 2, i), 0x80000000 | i + 1, 0, 0)
        entries[offset + 96 : offset + 96 + len(key)] = key
        struct.pack_into("<i", rankings, 8192 + i * 36 + 28, response.dirty)
        if response.active:
            struct.pack_into("<I", index, 368 + (i + 1) * 4, _address(2, 1, i))
        (path / f"f_{i + 1:06x}").write_bytes(body)
    for name, raw in [
        ("index", index),
        ("data_0", rankings),
        ("data_1", entries),
        ("data_2", headers),
    ]:
        (path / name).write_bytes(raw)


def _streams(response: Response) -> tuple[bytes, bytes]:
    payload = response.payload
    if payload is None:
        payload = {
            "five_hour": {"utilization": 14, "resets_at": _iso(NOW + 100)},
            "seven_day": {"utilization": 1, "resets_at": _iso(NOW + 200)},
        }
    body = json.dumps(payload).encode()
    if response.encoding == "zstd":
        body = zstandard.ZstdCompressor(write_content_size=False).compress(body)
    elif response.encoding == "gzip":
        body = gzip.compress(body)
    elif response.encoding == "deflate":
        body = zlib.compress(body)
    fields = (
        f"HTTP/1.1 {response.status} OK\0content-type: application/json\0"
        f"content-encoding: {response.encoding}\0\0"
    ).encode()
    timestamp = round((response.fetched + cache.TIME_EPOCH) * 1e6)
    # Include both extra flags and original-response-time as real Desktop does.
    metadata = struct.pack("<IIqqqI", 3 | 1 << 31, 6, timestamp, timestamp, timestamp, len(fields))
    metadata += fields
    metadata = struct.pack("<I", len(metadata)) + metadata
    return body, metadata


def _simple_cache(path: Path, *responses: Response, mtime: float = NOW) -> list[Path]:
    """Write a Chromium simple-cache directory the way Desktop does on macOS."""
    path.mkdir(parents=True, exist_ok=True)
    (path / "index").write_bytes(struct.pack("<QIII4x", cache.SIMPLE_MAGIC, 9, 0, 0))
    (path / "index-dir").mkdir(exist_ok=True)
    files = []
    for i, response in enumerate(responses):
        body, info = _streams(response)
        key = b"1/0/" + response.url
        raw = struct.pack("<QIII4x", cache.SIMPLE_MAGIC, 5, len(key), 0) + key + body
        raw += struct.pack("<QIII4x", cache.SIMPLE_EOF_MAGIC, 1, zlib.crc32(body), 0)
        raw += info + hashlib.sha256(key).digest()
        raw += struct.pack("<QIII4x", cache.SIMPLE_EOF_MAGIC, 3, zlib.crc32(info), len(info))
        entry = path / f"{i + 1:016x}_0"
        entry.write_bytes(raw)
        os.utime(entry, (mtime, mtime))
        files.append(entry)
    return files


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, UTC).isoformat()


def _sql_cache(path: Path, *shards: tuple[Response, ...]) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / "index").write_bytes(b"SQLCacheWal3")
    for number, responses in enumerate(shards):
        with closing(sqlite3.connect(path / f"sqldb{number}")) as connection:
            connection.executescript(
                "CREATE TABLE resources(res_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,"
                "last_used INTEGER NOT NULL,hints INTEGER NOT NULL,body_end INTEGER NOT NULL,"
                "bytes_usage INTEGER NOT NULL,doomed INTEGER NOT NULL,check_sum INTEGER NOT NULL,"
                "cache_key_hash INTEGER NOT NULL,cache_key TEXT NOT NULL,head BLOB);"
                "CREATE TABLE blobs(blob_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,"
                "res_id INTEGER NOT NULL,start INTEGER NOT NULL,end INTEGER NOT NULL,"
                "check_sum INTEGER NOT NULL,blob BLOB NOT NULL);"
                "CREATE TABLE meta(key LONGVARCHAR NOT NULL UNIQUE PRIMARY KEY, value LONGVARCHAR);"
                "INSERT INTO meta VALUES ('version', '8');"
            )
            for res_id, response in enumerate(responses, 1):
                body, head = _streams(response)
                connection.execute(
                    "INSERT INTO resources VALUES (?, 0, 0, ?, 0, ?, 123, 0, ?, ?)",
                    (res_id, len(body), response.state, (b"1/0/" + response.url).decode(), head),
                )
                split = len(body) // 2
                # Insert backwards to exercise ORDER BY start.
                for start, end in [(split, len(body)), (0, split)]:
                    connection.execute(
                        "INSERT INTO blobs(res_id, start, end, check_sum, blob) "
                        "VALUES (?, ?, ?, 456, ?)",
                        (res_id, start, end, body[start:end]),
                    )
            connection.commit()


def test_sql_reads_response_without_modifying_files(tmp_path: Path) -> None:
    _sql_cache(
        tmp_path,
        (Response(url=URL + b"?via=plan&pace=1"),),
        (Response(url=URL + b"-other", fetched=NOW + 1),),
    )
    original = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    responses = cache._open_cache(tmp_path).responses(URL, NOW - 60, NOW)
    assert len(responses) == 1
    result = cache.load_cached_json(tmp_path, URL, NOW - 60, NOW)
    assert result is not None and result.fetched_at == NOW
    assert result.data == {
        "five_hour": {"utilization": 14, "resets_at": _iso(NOW + 100)},
        "seven_day": {"utilization": 1, "resets_at": _iso(NOW + 200)},
    }
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == original


def test_sql_ignores_doomed_response(tmp_path: Path) -> None:
    _sql_cache(tmp_path, (Response(state=1),))
    assert cache.load_cached_json(tmp_path, URL, NOW - 60, NOW) is None


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE blobs SET start = start + 1, end = end + 1 WHERE start = 0",
        "UPDATE blobs SET start = start + 1 WHERE start > 0",
        "UPDATE blobs SET end = end + 1 WHERE start = 0",
        "UPDATE resources SET body_end = body_end + 1",
        "UPDATE resources SET body_end = body_end - 1",
        "UPDATE resources SET body_end = 0",
        f"UPDATE resources SET body_end = {cache.MAX_BODY + 1}",
    ],
    ids=["nonzero-start", "gap", "wrong-blob-length", "short", "long", "empty", "oversized"],
)
def test_sql_rejects_invalid_body(tmp_path: Path, statement: str) -> None:
    _sql_cache(tmp_path, (Response(),))
    with closing(sqlite3.connect(tmp_path / "sqldb0")) as connection:
        connection.execute(statement)
        connection.commit()
    assert cache.load_cached_json(tmp_path, URL, NOW - 60, NOW) is None


@pytest.mark.parametrize(
    "fetched,earliest", [(NOW - 7201, NOW - 10000), (NOW - 61, NOW - 60), (NOW + 61, NOW - 60)]
)
def test_sql_rejects_response_outside_freshness_window(
    tmp_path: Path, fetched: float, earliest: float
) -> None:
    _sql_cache(tmp_path, (Response(fetched=fetched),))
    assert cache.load_cached_json(tmp_path, URL, earliest, NOW) is None


def test_sql_skips_corrupt_shard(tmp_path: Path) -> None:
    _sql_cache(tmp_path, (), (Response(),))
    (tmp_path / "sqldb0").write_bytes(b"not SQLite")
    result = cache.load_cached_json(tmp_path, URL, NOW - 60, NOW)
    assert result is not None and result.fetched_at == NOW


def test_sql_selects_latest_response_across_shards(tmp_path: Path) -> None:
    _sql_cache(
        tmp_path,
        (Response(fetched=NOW - 10, payload={"old": True}), Response(payload={"new": True})),
        (Response(fetched=NOW - 5, payload={"middle": True}),),
    )
    assert len(cache._open_cache(tmp_path).responses(URL, NOW - 60, NOW)) == 3
    result = cache.load_cached_json(tmp_path, URL, NOW - 60, NOW)
    assert result is not None and result.fetched_at == NOW and result.data == {"new": True}


def test_sql_skips_invalid_row_within_shard(tmp_path: Path) -> None:
    _sql_cache(tmp_path, (Response(fetched=NOW + 1), Response()))
    with closing(sqlite3.connect(tmp_path / "sqldb0")) as connection:
        connection.execute("UPDATE resources SET head = ? WHERE res_id = 1", (b"invalid",))
        connection.commit()
    result = cache.load_cached_json(tmp_path, URL, NOW - 60, NOW)
    assert result is not None and result.fetched_at == NOW


def test_sql_shards_are_sorted_numerically_and_limited(tmp_path: Path) -> None:
    _sql_cache(tmp_path, *((Response(payload={"shard": i}),) for i in range(17)))
    for name in ["sqldb0-wal", "sqldb1-shm", "sqldb2-journal", "sqldb3extra"]:
        (tmp_path / name).write_bytes(b"ignored")
    responses = cache._open_cache(tmp_path).responses(URL, NOW - 60, NOW)
    assert [response.data["shard"] for response in responses] == list(range(16))


def test_sql_locked_shard_returns_no_response(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _sql_cache(tmp_path, (Response(),))
    original = {p.name: p.read_bytes() for p in tmp_path.iterdir()}

    def locked(database: str, *, uri: bool) -> sqlite3.Connection:
        assert database == f"{(tmp_path / 'sqldb0').as_uri()}?mode=ro&immutable=1"
        assert uri is True
        raise sqlite3.OperationalError("unable to open database file")

    monkeypatch.setattr(sqlite3, "connect", locked)
    assert cache.load_cached_json(tmp_path, URL, NOW - 60, NOW) is None
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == original


def test_sql_cache_supplies_desktop_reset_times(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    history = tmp_path / desktop.HISTORY_NAME
    history.write_text(
        json.dumps({"version": 2, "samples": [{"t": NOW * 1000, "org": "org-a", "u": {"fh": 14}}]}),
        encoding="utf-8",
    )
    _sql_cache(tmp_path / "Cache/Cache_Data", (Response(url=URL + b"?via=plan&pace=1"),))
    monkeypatch.setattr(desktop, "desktop_history_paths", lambda: (history,))
    quota = desktop.load_desktop_quota(NOW)
    assert quota is not None
    assert quota.current_reset_at == NOW + 100
    assert quota.weekly_reset_at == NOW + 200


@pytest.mark.parametrize("encoding", ["plain", "gzip", "deflate", "zstd"])
def test_reads_exact_cached_response_without_modifying_files(tmp_path: Path, encoding: str) -> None:
    _cache(tmp_path, Response(encoding=encoding))
    original = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    result = cache.load_cached_json(tmp_path, URL, NOW - 60, NOW)
    assert result is not None
    assert result.fetched_at == NOW
    assert result.data["five_hour"] == {"utilization": 14, "resets_at": _iso(NOW + 100)}
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == original


def test_selects_latest_response_time_not_creation_time(tmp_path: Path) -> None:
    _cache(tmp_path, Response(fetched=NOW - 10), Response(url=URL + b"?skip_spend=1"))
    result = cache.load_cached_json(tmp_path, URL, NOW - 60, NOW)
    assert result is not None and result.fetched_at == NOW


@pytest.mark.parametrize(
    "response",
    [
        Response(url=b"https://other.example/api/organizations/org-a/usage"),
        Response(url=URL.replace(b"org-a", b"org-b")),
        Response(url=URL + b"-other"),
        Response(dirty=1),
        Response(state=1),
        Response(active=False),
        Response(status=403),
        Response(fetched=NOW - 61),
        Response(fetched=NOW + 61),
        Response(payload=[]),
    ],
)
def test_rejects_unrelated_or_unusable_response(tmp_path: Path, response: Response) -> None:
    _cache(tmp_path, response)
    assert cache.load_cached_json(tmp_path, URL, NOW - 60, NOW) is None


def test_rejects_two_hour_old_cache_even_when_history_is_older(tmp_path: Path) -> None:
    _cache(tmp_path, Response(fetched=NOW - 7201))
    assert cache.load_cached_json(tmp_path, URL, NOW - 10000, NOW) is None


@pytest.mark.parametrize("filename", ["index", "data_0", "data_1", "data_2", "f_000001"])
def test_truncated_cache_is_unavailable(tmp_path: Path, filename: str) -> None:
    _cache(tmp_path, Response())
    (tmp_path / filename).write_bytes(b"invalid")
    assert cache.load_cached_json(tmp_path, URL, NOW - 60, NOW) is None


def test_rejects_changed_response_metadata(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _cache(tmp_path, Response())
    real_read = read_range

    def changed(path: Path, offset: int, length: int) -> bytes:
        raw = real_read(path, offset, length)
        return b"\xff" + raw[1:] if path.name == "data_1" else raw

    monkeypatch.setattr(cache, "read_range", changed)
    assert cache.load_cached_json(tmp_path, URL, NOW - 60, NOW) is None


@pytest.mark.parametrize("content_size", [True, False])
def test_zstd_decompression_output_is_bounded(content_size: bool) -> None:
    body = zstandard.ZstdCompressor(write_content_size=content_size).compress(
        b" " * (cache.MAX_BODY + 1)
    )
    with pytest.raises((ValueError, zstandard.ZstdError)):
        cache._decode(body, b"")


def test_rejects_truncated_zstd_frame() -> None:
    body = zstandard.ZstdCompressor(write_content_size=False).compress(b'{"a":1}')
    with pytest.raises(ValueError, match="Invalid Zstandard response"):
        cache._decode(body[:-1], b"")


def test_cache_enriches_history_only_for_latest_org(tmp_path: Path) -> None:
    history = tmp_path / desktop.HISTORY_NAME
    history.write_text(
        json.dumps(
            {"version": 2, "samples": [{"t": NOW * 1000, "org": "org-a", "u": {"fh": 14, "sd": 1}}]}
        ),
        encoding="utf-8",
    )
    _cache(tmp_path / "Cache/Cache_Data", Response())
    assert desktop._read_history(history, NOW) == desktop.DesktopQuota(
        14, 1, NOW, NOW + 100, NOW + 200
    )
    updated = json.loads(history.read_text())
    updated["samples"].append({"t": NOW * 1000, "org": "org-b", "u": {"fh": 5}})
    history.write_text(json.dumps(updated), encoding="utf-8")
    assert desktop._read_history(history, NOW) == desktop.DesktopQuota(5, None, NOW)


@pytest.mark.parametrize(
    "reset", [None, "bad", _iso(NOW), _iso(NOW + 604861), "2033-05-18T03:33:20"]
)
def test_reset_parser_rejects_unknown_past_naive_or_impossible_times(reset: object) -> None:
    assert desktop._reset_time({"utilization": 1, "resets_at": reset}, NOW, NOW + 604860) is None


def test_missing_or_unsupported_cache_does_not_hide_valid_percentages(tmp_path: Path) -> None:
    history = tmp_path / desktop.HISTORY_NAME
    history.write_text(
        json.dumps({"version": 2, "samples": [{"t": NOW * 1000, "org": "org-a", "u": {"fh": 14}}]}),
        encoding="utf-8",
    )
    assert desktop._read_history(history, NOW) == desktop.DesktopQuota(14, None, NOW)


def test_mismatched_cached_percentage_does_not_supply_reset_time() -> None:
    assert (
        desktop._reset_time({"utilization": 14, "resets_at": _iso(NOW + 100)}, NOW, NOW + 18060, 13)
        is None
    )


def test_fresher_cached_observation_replaces_throttled_history(tmp_path: Path) -> None:
    history = tmp_path / desktop.HISTORY_NAME
    history.write_text(
        json.dumps(
            {"version": 2, "samples": [{"t": NOW * 1000, "org": "org-a", "u": {"fh": 12, "sd": 0}}]}
        ),
        encoding="utf-8",
    )
    _cache(tmp_path / "Cache/Cache_Data", Response(fetched=NOW + 1))
    assert desktop._read_history(history, NOW + 1) == desktop.DesktopQuota(
        14, 1, NOW + 1, NOW + 100, NOW + 200
    )


@pytest.mark.skipif(sys.platform != "win32", reason="Windows sharing semantics")
def test_reads_file_opened_with_delete_access_on_windows(tmp_path: Path) -> None:
    from loaders._shared_cache_file import _kernel

    path = tmp_path / "cache-block"
    path.write_bytes(b"quota-data")
    kernel = _kernel()
    owner = kernel.CreateFileW(str(path), 0xC0010000, 7, None, 3, 0, None)
    try:
        assert read_range(path, 6, 4) == b"data"
    finally:
        kernel.CloseHandle(owner)


@pytest.mark.parametrize("next_file", [4, 1, 9, 2])
def test_entry_file_header_chain(tmp_path: Path, next_file: int) -> None:
    path = tmp_path / "Cache/Cache_Data"
    _cache(
        path,
        Response(url=b"https://other.example/x", encoding="plain"),
        Response(
            encoding="plain",
            payload={"five_hour": {"utilization": 90, "resets_at": _iso(NOW + 100)}},
        ),
    )
    entries = bytearray((path / "data_1").read_bytes())
    second = bytearray(entries[:8192] + entries[8448:8704])
    struct.pack_into("<H", second, 8, 4)
    struct.pack_into("<I", second, 8192, 65)
    (path / "data_4").write_bytes(second)
    struct.pack_into("<I", entries, 8196, _address(2, 4, 0))
    struct.pack_into("<H", entries, 10, next_file)
    (path / "data_1").write_bytes(entries[:8448])
    index = bytearray((path / "index").read_bytes())
    struct.pack_into("<I", index, 376, 0)
    (path / "index").write_bytes(index)
    result = cache.load_cached_json(path, URL, NOW - 60, NOW)
    if next_file != 4:
        assert result is None
        return
    assert result is not None
    assert result.data["five_hour"] == {"utilization": 90, "resets_at": _iso(NOW + 100)}
    history = tmp_path / desktop.HISTORY_NAME
    history.write_text(
        json.dumps(
            {"version": 2, "samples": [{"t": (NOW - 30) * 1000, "org": "org-a", "u": {"fh": 14}}]}
        )
    )
    quota = desktop._read_history(history, NOW)
    assert quota is not None
    assert quota.current_percent == 90
    assert quota.current_reset_at == NOW + 100


def test_entry_file_chain_stops_after_sixteen_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _cache(tmp_path, Response())
    for file in range(1, 18):
        raw = _block_file(file, 256, 0)
        struct.pack_into("<H", raw, 10, file + 1)
        (tmp_path / f"data_{file}").write_bytes(raw)
    reads: list[str] = []
    original = read_bounded

    def read(path: Path, limit: int) -> bytes:
        reads.append(path.name)
        return original(path, limit)

    monkeypatch.setattr(cache, "read_bounded", read)
    assert cache.load_cached_json(tmp_path, URL, NOW - 60, NOW) is None
    assert reads == ["index"] + [f"data_{file}" for file in range(1, 17)]


@pytest.mark.parametrize("encoding", ["plain", "gzip", "deflate", "zstd"])
def test_simple_cache_reads_response_with_query_without_modifying_files(
    tmp_path: Path, encoding: str
) -> None:
    _simple_cache(tmp_path, Response(url=URL + b"?via=plan", encoding=encoding))
    original = {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()}
    result = cache.load_cached_json(tmp_path, URL, NOW - 60, NOW)
    assert result is not None
    assert result.fetched_at == NOW
    assert result.data["five_hour"] == {"utilization": 14, "resets_at": _iso(NOW + 100)}
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()} == original


def test_simple_cache_selects_latest_response(tmp_path: Path) -> None:
    _simple_cache(tmp_path, Response(fetched=NOW - 10), Response(url=URL + b"?skip_spend=1"))
    result = cache.load_cached_json(tmp_path, URL, NOW - 60, NOW)
    assert result is not None and result.fetched_at == NOW


@pytest.mark.parametrize(
    "response",
    [
        Response(url=URL.replace(b"org-a", b"org-b")),
        Response(url=URL + b"-other"),
        Response(status=403),
        Response(fetched=NOW - 61),
        Response(fetched=NOW + 61),
        Response(payload=[]),
    ],
)
def test_simple_cache_rejects_unrelated_or_unusable_response(
    tmp_path: Path, response: Response
) -> None:
    _simple_cache(tmp_path, response)
    assert cache.load_cached_json(tmp_path, URL, NOW - 60, NOW) is None


@pytest.mark.parametrize("position", [40, -100, -30, -10])
def test_simple_cache_rejects_corrupt_or_half_written_entry(tmp_path: Path, position: int) -> None:
    (entry,) = _simple_cache(tmp_path, Response(encoding="plain"))
    raw = bytearray(entry.read_bytes())
    raw[position] ^= 0xFF
    entry.write_bytes(bytes(raw))
    os.utime(entry, (NOW, NOW))
    assert cache.load_cached_json(tmp_path, URL, NOW - 60, NOW) is None


def test_simple_cache_reads_only_matching_entries_in_full(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _simple_cache(
        tmp_path, Response(url=b"https://claude.ai/api/other", fetched=NOW - 5), Response()
    )
    full_reads: list[Path] = []

    def counting_read_bounded(path: Path, limit: int) -> bytes:
        full_reads.append(path)
        return read_bounded(path, limit)

    monkeypatch.setattr(cache, "read_bounded", counting_read_bounded)
    result = cache.load_cached_json(tmp_path, URL, NOW - 60, NOW)
    assert result is not None and result.fetched_at == NOW
    assert len(full_reads) == 1


def test_simple_cache_finds_plain_key_by_name_beyond_the_scan_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A freshly installed Desktop writes thousands of newer files within minutes.
    usage, *_ = _simple_cache(
        tmp_path, Response(), *(Response(url=b"https://claude.ai/api/other") for _ in range(3))
    )
    os.utime(usage, (NOW - 30, NOW - 30))
    usage.rename(tmp_path / cache._simple_name(b"1/0/" + URL))
    monkeypatch.setattr(cache, "MAX_SIMPLE_CANDIDATES", 1)
    result = cache.load_cached_json(tmp_path, URL, NOW - 60, NOW)
    assert result is not None and result.fetched_at == NOW


def test_simple_cache_skips_entries_not_written_recently(tmp_path: Path) -> None:
    _simple_cache(tmp_path, Response(), mtime=NOW - 7300)
    assert cache.load_cached_json(tmp_path, URL, NOW - 10000, NOW) is None


def test_simple_cache_fresh_response_outlives_stale_history(tmp_path: Path) -> None:
    # Desktop stopped appending to plan-usage-history.json; the history still
    # names the organization, and the cache supplies the current numbers.
    history = tmp_path / desktop.HISTORY_NAME
    history.write_text(
        json.dumps(
            {
                "version": 2,
                "samples": [
                    {
                        "t": (NOW - desktop.MAX_AGE_SECONDS - 1) * 1000,
                        "org": "org-a",
                        "u": {"fh": 5, "sd": 58},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    assert desktop._read_history(history, NOW) is None
    _simple_cache(tmp_path / "Cache/Cache_Data", Response(url=URL + b"?via=plan"))
    assert desktop._read_history(history, NOW) == desktop.DesktopQuota(
        14, 1, NOW, NOW + 100, NOW + 200
    )


@pytest.mark.parametrize("backend", ["block", "simple", "sql"])
def test_desktop_uses_newest_usable_cached_quota(tmp_path: Path, backend: str) -> None:
    path = tmp_path / "Cache/Cache_Data"
    responses = (
        Response(fetched=NOW - 5),
        Response(url=URL + b"?via=plan", payload={}),
    )
    if backend == "block":
        _cache(path, *responses)
    elif backend == "simple":
        _simple_cache(path, *responses)
    else:
        _sql_cache(path, responses)

    result = desktop._with_cached_usage(tmp_path / desktop.HISTORY_NAME, NOW, "org-a")
    assert result == desktop.DesktopQuota(14, 1, NOW - 5, NOW + 100, NOW + 200, org="org-a")
