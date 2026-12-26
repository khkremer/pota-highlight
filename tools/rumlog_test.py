#!/usr/bin/env python3
"""Sends one test QSO to RUMlogNG over UDP in the N1MM format.

Run it on the machine pota-highlight runs on, to check that RUMlogNG accepts
contacts from there. Standard library only, so no virtualenv is needed:

    python3 tools/rumlog_test.py --host 192.168.1.10        # to port 5555
    python3 tools/rumlog_test.py --host 192.168.1.10 --port 5555 --call N0CALL
    python3 tools/rumlog_test.py --dry-run       # print the datagram, send nothing

UDP has no acknowledgement: "sent" only means it left this machine. Check
RUMlogNG for the contact, then delete it there.
"""
import argparse
import socket
import sys
from datetime import datetime, timezone


def adif_field(name, value):
    return f"<{name}:{len(value)}>{value}"


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--host", help="RUMlogNG address (required unless --dry-run)")
    p.add_argument("--port", type=int, default=5555, help="RUMlogNG N1MM port (default %(default)s)")
    p.add_argument("--call", default="N0CALL", help="callsign of the test QSO (default %(default)s)")
    p.add_argument("--dry-run", action="store_true", help="print the datagram instead of sending it")
    args = p.parse_args()
    if not args.host and not args.dry_run:
        p.error("--host is required (the address of the machine running RUMlogNG)")

    now = datetime.now(timezone.utc)
    fields = {
        "CALL": args.call.upper(),
        "QSO_DATE": now.strftime("%Y%m%d"),
        "TIME_ON": now.strftime("%H%M%S"),
        "QSO_DATE_OFF": now.strftime("%Y%m%d"),
        "TIME_OFF": now.strftime("%H%M%S"),
        "BAND": "20m",
        "FREQ": "14.075500",
        "MODE": "FT8",
        "RST_SENT": "-10",
        "RST_RCVD": "-12",
        "GRIDSQUARE": "FN42",
        "STATE": "ME",
        "SIG": "POTA",
        "SIG_INFO": "US-0001",
        "QTH": "US-0001",
        "COMMENT": "[POTA US-0001 US-ME Acadia National Park] pota-highlight test, delete me",
    }
    record = "".join(adif_field(k, v) for k, v in fields.items()) + "<eor>"
    # N1MM's wrapper: RUMlogNG expects exactly one space after the length prefix
    message = f"<command:3>Log<parameters:{len(record)}> {record}".encode("utf-8")

    if args.dry_run:
        print(message.decode("utf-8"))
        return 0

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.sendto(message, (args.host, args.port))
        except OSError as e:
            print(f"send to {args.host}:{args.port} failed: {e}", file=sys.stderr)
            return 1
        local = sock.getsockname()
    print(f"sent {len(message)} bytes from {local[0]}:{local[1]} to {args.host}:{args.port}")
    print(f"look for {fields['CALL']} {fields['QSO_DATE']} {fields['TIME_ON']}Z "
          f"(SIG_INFO US-0001) in RUMlogNG, then delete it")
    return 0


if __name__ == "__main__":
    sys.exit(main())
