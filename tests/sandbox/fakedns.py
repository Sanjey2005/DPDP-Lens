"""Tests only: a tiny DNS server (UDP, standard library) for the request-forgery tests.

    python fakedns.py PORT NAME=IP NAME=IP1,IP2 ...

``NAME=IP`` always answers IP. ``NAME=IP1,IP2`` answers IP1 to the first A question and
IP2 to every later one: DNS rebinding. Every answer has TTL 0, so nothing should keep it.
AAAA questions get an empty answer; other names get NXDOMAIN. Each A question is printed
as one JSON line, ``{"name", "answer", "client"}``, so a test can count the questions.
It never forwards a question anywhere. Run in the sandbox test stack
(tests/sandbox/compose.test.yaml) and, on 127.0.0.1, by tests/test_urlcheck.py.
"""

import json
import socket
import struct
import sys


def reply(query: bytes, table: dict, seen: dict) -> tuple[bytes, dict | None]:
    """The answer to one query, and the log entry for an A question."""
    qid, flags = struct.unpack("!HH", query[:4])
    pos, labels = 12, []
    while query[pos]:
        labels.append(query[pos + 1 : pos + 1 + query[pos]].decode("ascii", "replace"))
        pos += query[pos] + 1
    qtype = struct.unpack("!H", query[pos + 1 : pos + 3])[0]
    question, name = query[12 : pos + 5], ".".join(labels).lower()
    ip, entry = None, None
    if name in table and qtype == 1:
        n = seen[name] = seen.get(name, -1) + 1
        ip = table[name][min(n, len(table[name]) - 1)]
        entry = {"name": name, "answer": ip}
    rcode = 0 if name in table else 3  # 3: NXDOMAIN
    flags = 0x8400 | (flags & 0x0100) | rcode  # an authoritative answer; RD copied
    header = struct.pack("!6H", qid, flags, 1, 1 if ip else 0, 0, 0)
    # The answer's name points back at the question (0xC00C); TTL 0.
    record = (
        struct.pack("!HHHIH", 0xC00C, 1, 1, 0, 4) + socket.inet_aton(ip) if ip else b""
    )
    return header + question + record, entry


def serve(sock: socket.socket, table: dict) -> None:
    seen: dict = {}
    while True:
        query, client = sock.recvfrom(512)
        try:
            data, entry = reply(query, table, seen)
        except (IndexError, struct.error):
            continue  # not a DNS question we understand
        sock.sendto(data, client)
        if entry:
            print(json.dumps(entry | {"client": client[0]}), flush=True)


def parse(pairs) -> dict:
    return {n.lower(): a.split(",") for n, a in (p.split("=", 1) for p in pairs)}


if __name__ == "__main__":
    port, *pairs = sys.argv[1:]
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("0.0.0.0", int(port)))
        serve(s, parse(pairs))
