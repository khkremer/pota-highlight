"""Just enough ADIF to read WSJT-X's logged records and write them back out."""
from __future__ import annotations

import re

# <NAME:length> or <NAME:length:type>; no length for <EOH>/<EOR>
_TAG = re.compile(r"<([A-Za-z0-9_]+)(?::(\d+)(?::[A-Za-z])?)?>")
_EOH = re.compile(r"<eoh>", re.IGNORECASE)


def parse_records(text: str) -> list[dict[str, str]]:
    """Returns the records in text as {FIELD: value}, in file order. Skips any header."""
    header = _EOH.search(text)
    pos = header.end() if header else 0
    records: list[dict[str, str]] = []
    fields: dict[str, str] = {}
    while match := _TAG.search(text, pos):
        name, length = match.group(1).upper(), match.group(2)
        pos = match.end()
        if length is None:
            if name == "EOR":
                records.append(fields)
                fields = {}
            continue
        fields[name] = text[pos:pos + int(length)]
        pos += int(length)
    return records


def format_record(fields: dict[str, str]) -> str:
    """One record, <EOR> included. Empty fields are left out."""
    return "".join(f"<{name}:{len(value)}>{value}"
                   for name, value in fields.items() if value) + "<EOR>"
