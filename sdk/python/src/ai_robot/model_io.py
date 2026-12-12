"""Bounded JSON data files shared by the classroom learning modules.

Loading never imports code. Saving validates before opening the destination and
atomically replaces it only after a complete temporary file has been written.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import tempfile

MAX_MODEL_BYTES = 2 * 1024 * 1024


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("JSON包含重复字段")
        result[key] = value
    return result


def _constant(value):
    raise ValueError("JSON不允许NaN或Infinity")


def _finite(value, depth=0):
    if depth > 64:
        raise ValueError("JSON嵌套过深")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("JSON数值必须有限")
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise ValueError("JSON对象字段必须为字符串")
        for item in value.values():
            _finite(item, depth + 1)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _finite(item, depth + 1)


def read_json(path, *, max_bytes=MAX_MODEL_BYTES):
    """Read at most ``max_bytes`` from one file handle and parse strict JSON."""
    if type(max_bytes) is not int or max_bytes < 1:
        raise ValueError("max_bytes必须为正整数")
    with Path(path).open("rb") as source:
        data = source.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("JSON文件超出大小限制")
    try:
        value = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_pairs,
                           parse_constant=_constant)
        _finite(value)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise ValueError("不是有效的有界UTF-8 JSON数据") from error
    return value


def write_json(path, data, *, max_bytes=MAX_MODEL_BYTES):
    """Atomically save strict JSON; callers may set an explicit byte limit."""
    if type(max_bytes) is not int or max_bytes < 1:
        raise ValueError("max_bytes必须为正整数")
    _finite(data)
    try:
        payload = json.dumps(data, ensure_ascii=False, allow_nan=False,
                             indent=2).encode("utf-8")
    except (TypeError, UnicodeError, RecursionError) as error:
        raise ValueError("不是可保存的JSON数据") from error
    if len(payload) > max_bytes:
        raise ValueError("JSON文件超出大小限制")
    target = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=target.parent,
                                         prefix=f".{target.name}.", suffix=".tmp",
                                         delete=False) as output:
            temporary = Path(output.name)
            output.write(payload)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


__all__ = ["read_json", "write_json", "MAX_MODEL_BYTES"]
