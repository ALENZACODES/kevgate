"""Parser for the text that QNX traceprinter prints for a .kev file.

The line format follows the QNX SDP 8.0 traceprinter output, as seen in the
real captures in traces/:

    t:clk_time CPU:cpu [class: event: [P1: [P2: ...]]]

clk_time is a CPU cycle count. traceprinter usually prints only the low
32 bits, and prints the high 32 bits in a CONTROL :TIME event at the start
of the trace and when the low part rolls over. The parser rebuilds a
monotonic 64 bit cycle count from that. A small backwards step in the low
part (events from the same moment can print slightly out of order) is not a
rollover: the low part only counts as wrapped when it drops by more than 2^31.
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
SEQ_RE = re.compile(r"sequence\s*=\s*(\S+)")
SEQ_NUM_RE = re.compile(r"^\d+$")
HALF = 1 << 31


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
    process_names: dict  # pid -> process name (from PROCCREATE_NAME)
    unparsed_lines: int = 0
    thread_names: dict = field(default_factory=dict)  # (pid, tid) -> thread name
    cpus: set = field(default_factory=set)
    buffer_sequences: list = field(default_factory=list)
    has_priorities: bool = False
    backsteps: int = 0
    malformed: list = field(default_factory=list)

    @property
    def synthetic(self) -> bool:
        return self.header.get("TRACE_NODENAME", "").startswith("kevgate-synthetic")

    @property
    def wide(self) -> bool:
        return self.has_priorities

    def to_us(self, cycles: int) -> float:
        return cycles * 1_000_000.0 / self.cycles_per_sec

    def pids_named(self, name: str) -> list:
        out = []
        for pid, pname in self.process_names.items():
            base = os.path.basename(pname)
            if pname == name or base == name or pname.endswith("/" + name):
                out.append(pid)
        return out

    def buffer_gaps(self) -> list:
        """Pairs (a, b) of consecutive CONTROL BUFFER sequence numbers with b != a + 1."""
        s = self.buffer_sequences
        return [(a, b) for a, b in zip(s, s[1:]) if b != a + 1]


def _split_rest(cls: str, rest: str) -> tuple[str, dict]:
    rest = rest.strip()
    params: dict = {}
    if cls == "USREVENT":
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
        tail = rest
        name = ""
    for k, v in KV_RE.findall(tail):
        params[k] = v.strip('"')
    return name, params


CONT_RE = re.compile(r'^\s*(?:[A-Za-z_][\w()>.\[\]\-]*\s*[:(]|"\s*\()')


def _is_continuation(raw: str, line: str) -> bool:
    if raw[:1].isspace():
        # an indented line is a continuation only if it looks like one (key:value, key(...), "--")
        body = line.strip()
        return bool(CONT_RE.match(body)) or body.startswith("--") or body == ""
    return bool(CONT_RE.match(line)) and not line.startswith("t:")


def parse_text(text: str) -> Trace:
    header: dict = {}
    events: list = []
    names: dict = {}
    tnames: dict = {}
    cpus: set = set()
    malformed: list = []
    seqs: list = []
    prio = False
    backsteps = 0
    prev_cycles = None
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
                    if last_lsb is not None and last_lsb - lsb > HALF:
                        msb += 1
            cls = m.group("cls")
            name, params = _split_rest(cls, m.group("rest"))
            if cls == "CONTROL" and name == "TIME":
                try:
                    if "msb" not in params:
                        raise ValueError
                    msb = int(params.get("msb", "0").rstrip(","), 16)
                except ValueError:
                    malformed.append(f"CONTROL TIME record at line {no} has a missing or malformed msb")
            if cls == "CONTROL" and name == "BUFFER":
                sm = SEQ_RE.search(m.group("rest"))
                if sm and SEQ_NUM_RE.match(sm.group(1).rstrip(",")):
                    seqs.append(int(sm.group(1).rstrip(",")))
                elif sm:
                    malformed.append(f"CONTROL BUFFER record at line {no} has a malformed sequence number "
                                     f"{sm.group(1)}")
                else:
                    malformed.append(f"CONTROL BUFFER record at line {no} has no sequence number")
            if cls == "THREAD" and "priority" in params:
                prio = True
                try:
                    int(str(params["priority"]).rstrip(","), 0)
                except ValueError:
                    malformed.append(f"THREAD event at line {no} has a malformed priority {params['priority']!r}")
            last_lsb = lsb
            cpu = int(m.group("cpu"))
            cpus.add(cpu)
            cyc = (msb << 32) | lsb
            if prev_cycles is not None and cyc < prev_cycles:
                backsteps += 1
            prev_cycles = cyc
            events.append(Event(cyc, cpu, cls, name, params, no))
            continue
        h = HEADER_RE.match(line)
        if h and not in_events:
            header[h.group("key")] = h.group("val")
            continue
        if events and in_events and _is_continuation(raw, line):
            # Continuation lines, for example the ppid/pid/name lines of
            # PROCESS :PROCCREATE_NAME, or pid/tid/name of PROCTHREAD_NAME.
            # In wide traces some continuation lines start at column 0.
            for k, v in KV_RE.findall(line):
                events[-1].params[k] = v.strip('"')
            continue
        if in_events:
            unparsed += 1
    for ev in events:
        if ev.cls != "PROCESS" or "name" not in ev.params:
            continue
        pid = ev.int_param("pid")
        if pid is None:
            continue
        if ev.name == "PROCTHREAD_NAME":
            tid = ev.int_param("tid")
            if tid is not None:
                tnames[(pid, tid)] = ev.params["name"]
        elif ev.name.startswith("PROCCREATE"):
            # PIDs are reused, so the latest name for a pid is the one that counts.
            names[pid] = ev.params["name"]
    try:
        cps = int(header.get("TRACE_CYCLES_PER_SEC", "0"))
    except ValueError:
        cps = 0
    if cps <= 0:
        raise ValueError("trace header has no TRACE_CYCLES_PER_SEC, is this traceprinter output?")
    tr = Trace(header, events, cps, names, unparsed, tnames, cpus, seqs, prio)
    tr.malformed = malformed
    tr.backsteps = backsteps
    return tr


def load(path: str, traceprinter: str | None = None) -> Trace:
    """Load traceprinter text, or a raw .kev file through traceprinter."""
    if path.endswith(".kev"):
        tool = traceprinter or shutil.which("traceprinter")
        if not tool:
            raise FileNotFoundError(
                "a .kev file needs traceprinter from QNX SDP 8.0 on PATH "
                "(source qnxsdp-env.sh); convert it on the host with traceprinter -f file.kev > file.txt"
            )
        out = subprocess.run([tool, "-f", path], check=True, capture_output=True, text=True)
        return parse_text(out.stdout)
    if path.endswith(".gz"):
        import gzip
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
            return parse_text(fh.read())
    with open(path, encoding="utf-8", errors="replace") as fh:
        return parse_text(fh.read())
