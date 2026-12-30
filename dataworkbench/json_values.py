"""Lossless conversion of engine values to JSON."""

import math
from collections.abc import Mapping
from datetime import date, time
from functools import singledispatch

from pydantic import JsonValue

MAX_SAFE_INTEGER = 2**53 - 1


@singledispatch
def to_json(value: object) -> JsonValue:
    """Convert one engine value, using text where JSON would lose detail."""
    return str(value)


@to_json.register(type(None))
@to_json.register(bool)
@to_json.register(str)
def _unchanged(value: JsonValue) -> JsonValue:
    return value


@to_json.register
def _integer(value: int) -> JsonValue:
    if abs(value) > MAX_SAFE_INTEGER:
        return str(value)
    return value


@to_json.register
def _float(value: float) -> JsonValue:
    if math.isfinite(value):
        return value
    return str(value)


@to_json.register(date)
@to_json.register(time)
def _moment(value: date | time) -> JsonValue:
    return value.isoformat()


@to_json.register
def _binary(value: bytes) -> JsonValue:
    return value.hex()


@to_json.register(list)
def _sequence(value: list[object]) -> JsonValue:
    return [to_json(item) for item in value]


@to_json.register(dict)
def _record(value: Mapping[str, object]) -> JsonValue:
    return {key: to_json(item) for key, item in value.items()}
