"""Text, JSON, JUnit XML and HTML output for kevgate results."""

from __future__ import annotations

import html
import json
from xml.sax.saxutils import escape, quoteattr

NAVY = "#011F5B"
RED = "#990000"
GREY = "#8a8f99"


def _st(s) -> dict:
    return {k: round(v, 2) for k, v in s.stats().items()}


def as_dict(metrics, verdicts, inversions, trace) -> dict:
    return {
        "target": metrics.target,
        "synthetic_trace": trace.synthetic,
        "trace_file": trace.header.get("TRACE_FILE_NAME", ""),
        "qnx_release": trace.header.get("TRACE_SYS_RELEASE", ""),
        "machine": trace.header.get("TRACE_MACHINE", ""),
        "cycles_per_sec": trace.cycles_per_sec,
        "events": len(trace.events),
        "cpus": sorted(trace.cpus),
        "wide_events_with_priorities": trace.wide,
        "buffer_sequence_gaps": len(trace.buffer_gaps()),
        "span_us": round(metrics.trace_span_us, 1),
        "cycles_seen": metrics.cycles_seen,
        "cycle_gaps": metrics.cycle_gaps,
        "late_cycles": metrics.late_cycles,
        "foreign_markers": metrics.foreign_markers,
        "wake_latency": _st(metrics.wake_latency),
        "start_lateness": _st(metrics.start_lateness),
        "period_jitter": _st(metrics.jitter),
        "cycle_elapsed": _st(metrics.elapsed),
        "mutex_blocked": _st(metrics.mutex_blocked),
        "post_unlock_dispatch": _st(metrics.post_unlock),
        "mutex_waits": len(metrics.mutex_waits),
        "mutex_addresses": sorted({w.mutex_addr for w in metrics.mutex_waits if w.mutex_addr}),
        "mutex_holders": sorted({w.holder for w in metrics.mutex_waits if w.holder}),
        "target_priority": metrics.target_priority,
        "verdicts": [
            {"check": v.key, "limit": v.limit, "measured": round(v.measured, 2), "pass": v.passed}
            for v in verdicts
        ],
        "inversion_candidates": [
            {"at_us": round(w.start_us, 1), "wait_us": round(w.blocked_us if w.blocked_us is not None else w.total_us, 1),
             "mutex": w.mutex_addr, "holder": w.holder, "trace_line": w.line_no,
             "ran_meanwhile": [{"thread": k, "us": round(v, 1),
                                "priority": w.others_prio.get(k)} for k, v in who]}
            for w, who in inversions
        ],
        "pass": all(v.passed for v in verdicts) and not inversions,
    }


def text(d: dict) -> str:
    lines = []
    if d["synthetic_trace"]:
        lines.append("note: this trace is a synthetic fixture, not a capture from a QNX target")
    lines.append(f"target {d['target']}  QNX {d['qnx_release'] or '?'} {d['machine']}  "
                 f"{d['events']} events over {d['span_us'] / 1000:.1f} ms  "
                 f"{'wide events, priorities known' if d['wide_events_with_priorities'] else 'fast events, no priorities'}")
    for key in ("wake_latency", "start_lateness", "period_jitter", "cycle_elapsed", "mutex_blocked", "post_unlock_dispatch"):
        s = d[key]
        lines.append(f"  {key:<21} n={s['count']:<5} p50={s['p50_us']:>8.1f} us  "
                     f"p99={s['p99_us']:>8.1f} us  max={s['max_us']:>8.1f} us")
    lines.append(f"  cycles seen {d['cycles_seen']}, cycle number gaps {d['cycle_gaps']}, "
                 f"late cycles (start lateness >= period) {d['late_cycles']}, mutex waits {d['mutex_waits']}")
    if d["mutex_waits"]:
        lines.append(f"  mutex {', '.join(d['mutex_addresses']) or 'address not seen'}, "
                     f"released by {', '.join(d['mutex_holders']) or 'unknown'}")
    lines.append("")
    if d.get("invalid"):
        for p in d["invalid"]:
            lines.append(f"  [INVALID] {p}")
        lines.append("")
        lines.append("RESULT: INVALID TRACE")
        return "\n".join(lines)
    for v in d["verdicts"]:
        mark = "PASS" if v["pass"] else "FAIL"
        lines.append(f"  [{mark}] {v['check']:<24} measured {v['measured']:>9.1f}  limit {v['limit']:>9.1f}")
    invs = d["inversion_candidates"]
    kind = "priority inversion" if d.get("inversion_mode") == "priority" else "priority inversion candidate"
    for inv in invs[:5]:
        who = ", ".join(f"{w['thread']} ran {w['us']:.0f} us" + (f" at priority {w['priority']}" if w['priority'] is not None else "")
                        for w in inv["ran_meanwhile"][:3])
        lines.append(f"  [FAIL] {kind} at {inv['at_us'] / 1000:.2f} ms (trace line {inv['trace_line']}): "
                     f"blocked {inv['wait_us']:.0f} us on mutex {inv['mutex']} held by {inv['holder']} while {who}")
    if len(invs) > 5:
        lines.append(f"  ... and {len(invs) - 5} more")
    if invs and d.get("inversion_mode") != "priority":
        lines.append("  note: fast mode trace, thread priorities are not recorded, so these are candidates")
    lines.append("")
    lines.append("RESULT: PASS" if d["pass"] else "RESULT: FAIL")
    return "\n".join(lines)


def to_json(d: dict) -> str:
    return json.dumps(d, indent=2)


def junit(d: dict, suite: str = "kevgate") -> str:
    if d.get("invalid"):
        msg = quoteattr("; ".join(d["invalid"]))
        return (f'<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name={quoteattr(suite)} tests="1" '
                f'failures="0" errors="1">\n  <testcase classname="kevgate" name="trace_valid">'
                f'<error message={msg}/></testcase>\n</testsuite>\n')
    cases = []
    for v in d["verdicts"]:
        body = "" if v["pass"] else (
            f"<failure message={quoteattr(f'{v['check']} {v['measured']} over limit {v['limit']}')}/>")
        cases.append(f'  <testcase classname="kevgate" name={quoteattr(v["check"])}>{body}</testcase>')
    inv = d["inversion_candidates"]
    body = "" if not inv else f"<failure message={quoteattr(f'{len(inv)} priority inversion candidate(s)')}/>"
    cases.append(f'  <testcase classname="kevgate" name="priority_inversion">{body}</testcase>')
    fails = sum(1 for v in d["verdicts"] if not v["pass"]) + (1 if inv else 0)
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name={quoteattr(suite)} '
            f'tests="{len(cases)}" failures="{fails}" errors="0">\n' + "\n".join(cases) + "\n</testsuite>\n")


def _bar_svg(values: list, limit: float | None, width: int = 640, height: int = 120) -> str:
    if not values:
        return "<p>No samples.</p>"
    if len(values) > 400:
        size = -(-len(values) // 400)
        values = [max(values[i:i + size]) for i in range(0, len(values), size)]
    top = max(max(values), limit or 0) * 1.1 or 1.0
    n = len(values)
    step = width / n
    bars = []
    for i, v in enumerate(values):
        h = v / top * (height - 10)
        color = RED if limit is not None and v > limit else NAVY
        bars.append(f'<rect x="{i * step:.2f}" y="{height - h:.2f}" width="{max(step - 0.5, 0.5):.2f}" '
                    f'height="{h:.2f}" fill="{color}"/>')
    line = ""
    if limit is not None:
        y = height - limit / top * (height - 10)
        line = f'<line x1="0" x2="{width}" y1="{y:.2f}" y2="{y:.2f}" stroke="{RED}" stroke-dasharray="4 3"/>'
    return (f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" role="img">'
            + "".join(bars) + line + "</svg>")


def _timeline_svg(metrics, trace, pid: int, tid: int, holder_tid, width: int = 720) -> str:
    """Scheduling timeline around the longest mutex wait (or the first cycle)."""
    waits = metrics.mutex_waits
    if waits:
        w = max(waits, key=lambda x: x.total_us)
        a = w.start_us - 300
        b = w.start_us + w.total_us + 300
    elif metrics.cycles:
        a = metrics.cycles[0]["start_us"] - 100
        b = a + 2500
    else:
        return "<p>Nothing to draw.</p>"
    rows = [(pid, tid, "control thread")]
    if holder_tid is not None:
        rows.append((pid, int(holder_tid), "lock holder"))
    seen = {(pid, tid), (pid, int(holder_tid)) if holder_tid is not None else (pid, tid)}
    for s, e, p, t in metrics.segments:
        if e > a and s < b and (p, t) not in seen and p == pid:
            seen.add((p, t))
            rows.append((p, t, f"thread {t}"))
    rh = 26
    height = 30 + rh * len(rows) + 30
    span = max(b - a, 1.0)
    x = lambda us: 150 + (us - a) / span * (width - 170)
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" role="img">']
    for i, (p, t, label) in enumerate(rows):
        y = 24 + i * rh
        pr = ""
        out.append(f'<text x="4" y="{y + 15}" font-size="12" fill="{NAVY}">{html.escape(label)} ({p}/{t})</text>')
        out.append(f'<line x1="150" x2="{width - 20}" y1="{y + 18}" y2="{y + 18}" stroke="#ddd"/>')
        for s, e, sp, st in metrics.segments:
            if (sp, st) != (p, t) or e <= a or s >= b:
                continue
            x1, x2 = x(max(s, a)), x(min(e, b))
            out.append(f'<rect x="{x1:.1f}" y="{y + 4}" width="{max(x2 - x1, 0.6):.1f}" height="14" fill="{NAVY}"/>')
    if waits:
        w = max(waits, key=lambda x: x.total_us)
        y = 24
        x1, x2 = x(w.start_us), x(w.start_us + (w.blocked_us if w.blocked_us is not None else w.total_us))
        out.append(f'<rect x="{x1:.1f}" y="{y + 2}" width="{max(x2 - x1, 0.6):.1f}" height="18" fill="none" stroke="{RED}" stroke-width="2"/>')
        out.append(f'<text x="{x1:.1f}" y="{height - 8}" font-size="12" fill="{RED}">blocked on mutex {html.escape(w.mutex_addr or "?")}, '
                   f'released by {html.escape(w.holder or "?")}, trace line {w.line_no}</text>')
    for c in metrics.cycles:
        if a <= c["start_us"] <= b:
            xx = x(c["start_us"])
            out.append(f'<line x1="{xx:.1f}" x2="{xx:.1f}" y1="18" y2="{24 + rh * len(rows)}" stroke="{GREY}" stroke-dasharray="3 3"/>')
    out.append(f'<text x="150" y="14" font-size="11" fill="#555">{a / 1000:.3f} ms</text>')
    out.append(f'<text x="{width - 90}" y="14" font-size="11" fill="#555">{b / 1000:.3f} ms</text>')
    out.append("</svg>")
    return "".join(out)


def html_report(d: dict, metrics, budget: dict, title: str, trace=None, pid: int = 0, tid: int = 0) -> str:
    lim = budget["budget"]
    res = d.get("result", "PASS" if d["pass"] else "FAIL")
    ok = res == "PASS"
    rows = "".join(
        f"<tr><td>{html.escape(v['check'])}</td><td>{v['measured']:.1f}</td><td>{v['limit']:.1f}</td>"
        f"<td class=\"{'pass' if v['pass'] else 'fail'}\">{'PASS' if v['pass'] else 'FAIL'}</td></tr>"
        for v in d["verdicts"])
    inv = "".join(
        f"<li>At {i['at_us'] / 1000:.2f} ms (trace line {i['trace_line']}) the target was blocked "
        f"{i['wait_us']:.0f} us on mutex {html.escape(i['mutex'] or '?')} held by {html.escape(i['holder'] or '?')}. Ran meanwhile: "
        + ", ".join(f"{html.escape(w['thread'])} ({w['us']:.0f} us)" for w in i["ran_meanwhile"][:4]) + "</li>"
        for i in d["inversion_candidates"][:20]) or "<li>None found.</li>"
    invalid = "".join(f"<li>{html.escape(p)}</li>" for p in d.get("invalid", []))
    note = ("<p class=\"note\">This report was built from a synthetic fixture trace, not a capture "
            "from a QNX target.</p>" if d["synthetic_trace"] else "")
    if invalid:
        note += f"<p class=\"note\">Invalid trace:</p><ul>{invalid}</ul>"
    holder_tid = budget.get("target", {}).get("lock_holder_tid")
    timeline = _timeline_svg(metrics, trace, pid, tid, holder_tid) if pid else ""
    late = sum(1 for c in metrics.cycles if c["late_us"] is not None and c["late_us"] >= lim.get("period_us", 0))
    coverage = (f"<tr><td>cycle start markers seen</td><td>{d['cycles_seen']}</td></tr>"
                f"<tr><td>wake latency samples</td><td>{d['wake_latency']['count']}</td></tr>"
                f"<tr><td>cycle elapsed samples</td><td>{d['cycle_elapsed']['count']}</td></tr>"
                f"<tr><td>markers from another thread (ignored)</td><td>{d['foreign_markers']}</td></tr>")
    integrity = (f"<tr><td>CPUs in trace</td><td>{', '.join(map(str, d['cpus']))}</td></tr>"
                 f"<tr><td>CONTROL BUFFER sequence gaps</td><td>{d['buffer_sequence_gaps']}</td></tr>"
                 f"<tr><td>events</td><td>{d['events']}</td></tr>"
                 f"<tr><td>priorities recorded (wide events)</td><td>{'yes' if d['wide_events_with_priorities'] else 'no'}</td></tr>")
    deadlines = (f"<tr><td>late cycles (start lateness at least one period)</td><td>{late}</td></tr>"
                 f"<tr><td>start lateness p50 / p99 / max (us)</td><td>{d['start_lateness']['p50_us']:.0f} / "
                 f"{d['start_lateness']['p99_us']:.0f} / {d['start_lateness']['max_us']:.0f}</td></tr>"
                 f"<tr><td>gaps in cycle numbers</td><td>{d['cycle_gaps']}</td></tr>")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="author" content="John Khan"><title>{html.escape(title)}</title>
<style>
body{{font-family:system-ui,Segoe UI,Arial,sans-serif;color:#1a1a1a;background:#fff;margin:2rem auto;max-width:780px;padding:0 1rem}}
h1{{color:{NAVY};margin-bottom:.2rem}} h2{{color:{NAVY};font-size:1.05rem;margin-top:1.6rem}}
.verdict{{display:inline-block;padding:.3rem .8rem;color:#fff;font-weight:700;border-radius:4px;background:{NAVY if ok else RED}}}
table{{border-collapse:collapse;width:100%}} td,th{{border-bottom:1px solid #ddd;padding:.35rem;text-align:left}}
th{{color:{NAVY}}} .pass{{color:{NAVY};font-weight:700}} .fail{{color:{RED};font-weight:700}}
.note{{border-left:4px solid {RED};padding-left:.6rem}} .meta{{color:#555}}
</style></head><body>
<h1>kevgate timing report</h1>
<p class="meta">{html.escape(d['target'])} | QNX {html.escape(d['qnx_release'] or '?')} {html.escape(d['machine'])} |
{d['events']} events over {d['span_us'] / 1000:.1f} ms | {d['cycles_seen']} cycles</p>
<p><span class="verdict">{res}</span></p>{note}
<h2>Budget checks</h2><table><tr><th>Check</th><th>Measured</th><th>Limit</th><th>Result</th></tr>{rows}</table>
<h2>Scheduling timeline around the longest mutex wait</h2>
<p class="meta">Bars are time a thread was running. Dashed lines are cycle starts. The red box is the blocked interval.</p>
{timeline}
<h2>Deadline misses</h2><table>{deadlines}</table>
<h2>Sample coverage</h2><table>{coverage}</table>
<h2>Trace integrity</h2><table>{integrity}</table>
<h2>Wake latency per wakeup (us)</h2>
{_bar_svg(metrics.wake_latency.values_us, lim.get('wake_latency_max_us'))}
<h2>Cycle start lateness per cycle (us)</h2>
{_bar_svg(metrics.start_lateness.values_us, lim.get('period_us'))}
<h2>Priority inversion candidates</h2><ul>{inv}</ul>
</body></html>
"""
