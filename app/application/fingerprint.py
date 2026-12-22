"""Стабильный отпечаток фильтров для привязки cursor."""

import hashlib
import json


def filters_fingerprint(values: dict[str, object]) -> str:
    payload = json.dumps(
        values,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
