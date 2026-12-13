"""Text, JSON, JUnit XML and HTML output for kevgate results."""

from __future__ import annotations

import html
import json
from xml.sax.saxutils import escape, quoteattr

NAVY = "#011F5B"
RED = "#990000"


def as_dict(metrics, verdicts, inversions, trace) -> dict:
    return {
        "target": metrics.target,
        "synthetic_trace": trace.synthetic,
        "trace_file": trace.header.get("TRACE_FILE_NAME", ""),
        "qnx_release": trace.header.get("TRACE_SYS_RELEASE", ""),
        "machine": trace.header.get("TRACE_MACHINE", ""),
        "cycles_per_sec": trace.cycles_per_sec,
        "events": len(trace.events),
        "span_us": round(metrics.trace_span_us, 1),
        "cycles_seen": metrics.cycles_seen,
        "missed_cycles": metrics.missed_cycles,
        "wake_latency": {k: round(v, 2) for k, v in metrics.wake_latency.stats().items()},
        "period_jitter": {k: round(v, 2) for k, v in metrics.jitter.stats().items()},
        "exec_time": {k: round(v, 2) for k, v in metrics.exec_time.stats().items()},
        "mutex_waits": len(metrics.mutex_blocks),
        "verdicts": [
            {"check": v.key, "limit": v.limit, "measured": round(v.measured, 2), "pass": v.passed}
            for v in verdicts
        ],
        "inversion_candidates": [
            {"at_us": round(b.start_us, 1), "wait_us": round(b.duration_us, 1),
             "ran_meanwhile": [{"thread": k, "us": round(v, 1)} for k, v in who]}
            for b, who in inversions
        ],
        "pass": all(v.passed for v in verdicts) and not inversions,
    }


def text(d: dict) -> str:
    lines = []
    if d["synthetic_trace"]:
        lines.append("note: this trace is a synthetic fixture, not a capture from a QNX target")
    lines.append(f"target {d['target']}  QNX {d['qnx_release'] or '?'} {d['machine']}  "
                 f"{d['events']} events over {d['span_us'] / 1000:.1f} ms")
    for key in ("wake_latency", "period_jitter", "exec_time"):
        s = d[key]
        lines.append(f"  {key:<14} n={s['count']:<5} p50={s['p50_us']:>8.1f} us  "
                     f"p99={s['p99_us']:>8.1f} us  max={s['max_us']:>8.1f} us")
    lines.append(f"  cycles seen {d['cycles_seen']}, missed {d['missed_cycles']}, mutex waits {d['mutex_waits']}")
    lines.append("")
    for v in d["verdicts"]:
        mark = "PASS" if v["pass"] else "FAIL"
        lines.append(f"  [{mark}] {v['check']:<22} measured {v['measured']:>9.1f}  limit {v['limit']:>9.1f}")
    invs = d["inversion_candidates"]
    for inv in invs[:5]:
        who = ", ".join(f"{w['thread']} ran {w['us']:.0f} us" for w in inv["ran_meanwhile"][:3])
        lines.append(f"  [FAIL] priority inversion candidate at {inv['at_us'] / 1000:.2f} ms: "
                     f"waited {inv['wait_us']:.0f} us on a mutex while {who}")
    if len(invs) > 5:
        lines.append(f"  ... and {len(invs) - 5} more priority inversion candidates")
    lines.append("")
    lines.append("RESULT: PASS" if d["pass"] else "RESULT: FAIL")
    return "\n".join(lines)


def to_json(d: dict) -> str:
    return json.dumps(d, indent=2)


def junit(d: dict, suite: str = "kevgate") -> str:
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
            f'tests="{len(cases)}" failures="{fails}">\n' + "\n".join(cases) + "\n</testsuite>\n")


def _bar_svg(values: list, limit: float | None, width: int = 640, height: int = 120) -> str:
    if not values:
        return "<p>No samples.</p>"
    if len(values) > 400:  # keep the page light: one bar per bucket, showing the bucket maximum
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


def html_report(d: dict, metrics, budget: dict, title: str) -> str:
    lim = budget["budget"]
    ok = d["pass"]
    rows = "".join(
        f"<tr><td>{html.escape(v['check'])}</td><td>{v['measured']:.1f}</td><td>{v['limit']:.1f}</td>"
        f"<td class=\"{'pass' if v['pass'] else 'fail'}\">{'PASS' if v['pass'] else 'FAIL'}</td></tr>"
        for v in d["verdicts"])
    inv = "".join(
        f"<li>At {i['at_us'] / 1000:.2f} ms the target waited {i['wait_us']:.0f} us on a mutex. Ran meanwhile: "
        + ", ".join(f"{html.escape(w['thread'])} ({w['us']:.0f} us)" for w in i["ran_meanwhile"][:4]) + "</li>"
        for i in d["inversion_candidates"][:20]) or "<li>None found.</li>"
    note = ("<p class=\"note\">This report was built from a synthetic fixture trace, not a capture "
            "from a QNX target.</p>" if d["synthetic_trace"] else "")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="author" content="John Khan"><title>{html.escape(title)}</title>
<style>
body{{font-family:system-ui,Segoe UI,Arial,sans-serif;color:#1a1a1a;background:#fff;margin:2rem auto;max-width:760px;padding:0 1rem}}
h1{{color:{NAVY};margin-bottom:.2rem}} h2{{color:{NAVY};font-size:1.05rem;margin-top:1.6rem}}
.verdict{{display:inline-block;padding:.3rem .8rem;color:#fff;font-weight:700;border-radius:4px;background:{NAVY if ok else RED}}}
table{{border-collapse:collapse;width:100%}} td,th{{border-bottom:1px solid #ddd;padding:.35rem;text-align:left}}
th{{color:{NAVY}}} .pass{{color:{NAVY};font-weight:700}} .fail{{color:{RED};font-weight:700}}
.note{{border-left:4px solid {RED};padding-left:.6rem}} .meta{{color:#555}}
</style></head><body>
<h1>kevgate timing report</h1>
<p class="meta">{html.escape(d['target'])} | QNX {html.escape(d['qnx_release'] or '?')} {html.escape(d['machine'])} |
{d['events']} events over {d['span_us'] / 1000:.1f} ms | {d['cycles_seen']} cycles</p>
<p><span class="verdict">{'PASS' if ok else 'FAIL'}</span></p>{note}
<h2>Budget checks</h2><table><tr><th>Check</th><th>Measured</th><th>Limit</th><th>Result</th></tr>{rows}</table>
<h2>Wake latency per wakeup (us), limit line is the max budget</h2>
{_bar_svg(metrics.wake_latency.values_us, lim.get('wake_latency_max_us'))}
<h2>Period jitter per cycle (us)</h2>
{_bar_svg(metrics.jitter.values_us, lim.get('jitter_max_us'))}
<h2>Priority inversion candidates</h2><ul>{inv}</ul>
</body></html>
"""
