"""Parser for the text that QNX traceprinter prints for a .kev file.

The line format follows the QNX SDP 8.0 traceprinter and SAT docs:

    t:clk_time CPU:cpu [class: event: [P1: [P2: ...]]]

clk_time is a CPU cycle count. traceprinter usually prints only the low
32 bits and prints the high 32 bits at the start of the trace and when the
low part rolls over, either as a CONTROL :TIME event (msb/lsb) or inline.
The parser rebuilds a monotonic 64 bit cycle count from that.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field

EVENT_RE = re.compile(
    r"^t:(?P<t1>0x[0-9a-fA-F]+)(?::(?P<t2>0x[0-9a-fA-F]+))?\s+CPU:(?P<cpu>\d+)\s+"
    r"(?P<cls>[A-Z_]+)\s*:\s*(?P<rest>.*)$"
)
HEADER_RE = re.compile(r"^\s*(?P<key>[A-Z_]+)::\s*(?P<val>.*?)\s*$")
KV_RE = re.compile(r'([A-Za-z_][\w()]*):("[^"]*"|[^\s,]+)')


@dataclass
class Event:
    cycles: int
    cpu: int
    cls: str
    name: str
    params: dict = field(default_factory=dict)
    line_no: int = 0

    def int_param(self, key: str, default: int | None = None) -> int | None:
        value = self.params.get(key)
        if value is None:
            return default
        try:
            return int(str(value).rstrip(","), 0)
        except ValueError:
            return default


@dataclass
class Trace:
    header: dict
    events: list
    cycles_per_sec: int
    process_names: dict  # pid -> name
    unparsed_lines: int = 0

    @property
    def synthetic(self) -> bool:
        return self.header.get("TRACE_NODENAME", "").startswith("kevgate-synthetic")

    def to_us(self, cycles: int) -> float:
        return cycles * 1_000_000.0 / self.cycles_per_sec

    def pids_named(self, name: str) -> list:
        out = []
        for pid, pname in self.process_names.items():
            base = os.path.basename(pname)
            if pname == name or base == name or pname.endswith("/" + name):
                out.append(pid)
        return out


def _split_rest(cls: str, rest: str) -> tuple[str, dict]:
    rest = rest.strip()
    params: dict = {}
    if cls == "USREVENT":
        # USREVENT:EVENT:111, d0:0x00000001 d1:0x0000000b
        # USREVENT:EVENT:555 STR:"Hello world"
        m = re.match(r"EVENT:(\d+),?\s*(.*)$", rest)
        if m:
            params["id"] = m.group(1)
            for k, v in KV_RE.findall(m.group(2)):
                params[k] = v.strip('"')
            return "EVENT", params
    if not rest:
        return "", params
    first, _, tail = rest.partition(" ")
    name = first.rstrip(",")
    if ":" in name and cls != "KER_CALL" and cls != "KER_EXIT":
        # Event with no name, only parameters.
        tail = rest
        name = ""
    for k, v in KV_RE.findall(tail):
        params[k] = v.strip('"')
    return name, params


def parse_text(text: str) -> Trace:
    header: dict = {}
    events: list = []
    names: dict = {}
    msb = 0
    last_lsb = None
    unparsed = 0
    in_events = False
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if not line:
            continue
        if "-- KERNEL EVENTS --" in line:
            in_events = True
            continue
        m = EVENT_RE.match(line)
        if m:
            in_events = True
            if m.group("t2"):
                msb = int(m.group("t1"), 16)
                lsb = int(m.group("t2"), 16)
            else:
                value = int(m.group("t1"), 16)
                if value > 0xFFFFFFFF:
                    msb, lsb = value >> 32, value & 0xFFFFFFFF
                else:
                    lsb = value
                    if last_lsb is not None and lsb < last_lsb:
                        msb += 1
            cls = m.group("cls")
            name, params = _split_rest(cls, m.group("rest"))
            if cls == "CONTROL" and name == "TIME":
                try:
                    msb = int(params.get("msb", "0").rstrip(","), 16)
                except ValueError:
                    pass
            last_lsb = lsb
            ev = Event((msb << 32) | lsb, int(m.group("cpu")), cls, name, params, no)
            events.append(ev)
            continue
        h = HEADER_RE.match(line)
        if h and not in_events:
            header[h.group("key")] = h.group("val")
            continue
        if raw[:1].isspace() and events:
            # Continuation line, for example the ppid/pid/name lines of
            # PROCESS :PROCCREATE_NAME.
            for k, v in KV_RE.findall(line):
                events[-1].params[k] = v.strip('"')
            ev = events[-1]
            if ev.cls == "PROCESS" and "name" in ev.params and "pid" in ev.params:
                pid = ev.int_param("pid")
                if pid is not None:
                    names[pid] = ev.params["name"]
            continue
        if in_events:
            unparsed += 1
    for ev in events:
        if ev.cls == "PROCESS" and "name" in ev.params:
            pid = ev.int_param("pid")
            if pid is not None:
                names.setdefault(pid, ev.params["name"])
    try:
        cps = int(header.get("TRACE_CYCLES_PER_SEC", "0"))
    except ValueError:
        cps = 0
    if cps <= 0:
        raise ValueError("trace header has no TRACE_CYCLES_PER_SEC, is this traceprinter output?")
    return Trace(header, events, cps, names, unparsed)


def load(path: str, traceprinter: str | None = None) -> Trace:
    """Load traceprinter text, or a raw .kev file through traceprinter."""
    if path.endswith(".kev"):
        tool = traceprinter or shutil.which("traceprinter")
        if not tool:
            raise FileNotFoundError(
                "a .kev file needs traceprinter from QNX SDP 8.0 on PATH "
                "(source qnxsdp-env.sh), or convert it on the target first"
            )
        out = subprocess.run([tool, "-f", path], check=True, capture_output=True, text=True)
        return parse_text(out.stdout)
    with open(path, encoding="utf-8", errors="replace") as fh:
        return parse_text(fh.read())
