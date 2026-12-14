"""Text, JSON, JUnit XML and HTML output for kevgate results."""

from __future__ import annotations

import html
import json
from xml.sax.saxutils import escape, quoteattr

NAVY = "#011F5B"
RED = "#990000"
GREY = "#8a8f99"
PALETTE = ["#011F5B", "#990000", "#3b6fb6", "#c0603a", "#5b8a3c", "#7a5aa6", "#b58900", "#3a8f8a"]


def _st(s) -> dict:
    return {k: round(v, 2) for k, v in s.stats().items()}


def inheritance(metrics) -> dict:
    """Blocks in which the holder ran at the target's priority (priority inheritance)."""
    waits = [w for w in metrics.mutex_waits if w.holder is not None]
    tp = metrics.target_priority
    # per block, judged against the target priority in force while the holder ran
    # (Wait.boost), not against the target's final priority
    boosted = sum(1 for w in waits if getattr(w, "boost", "unknown") == "boosted")
    unknown = sum(1 for w in waits if getattr(w, "boost", "unknown") == "unknown")
    lower = 0
    for w in waits:
        hid = w.holder.split()[0]
        if any(not k.startswith("1/1 ") and k.split()[0] != hid and any(p < (tp or 0) for p in pr)
               for k, pr in w.others_prio.items()):
            lower += 1
    return {"blocks": len(waits), "holder_ran_at_target_priority": boosted,
            "holder_boost_unknown": unknown,
            "lower_priority_non_holder_ran": lower}


def as_dict(metrics, verdicts, findings, trace) -> dict:
    inh = inheritance(metrics) if trace.wide else None
    return {
        "target": metrics.target,
        "synthetic_trace": trace.synthetic,
        "trace_file": trace.header.get("TRACE_FILE_NAME", ""),
        "qnx_release": trace.header.get("TRACE_SYS_RELEASE", ""),
        "machine": trace.header.get("TRACE_MACHINE", ""),
        "cycles_per_sec": trace.cycles_per_sec,
        "events": len(trace.events),
        "cpus": sorted(trace.cpus),
        "cpu_count": max(len(trace.cpus), int(trace.header.get("TRACE_CPU_NUM", "1") or 1)),
        "unparsed_lines": trace.unparsed_lines,
        "wide_events_with_priorities": trace.wide,
        "buffer_sequence_gaps": len(trace.buffer_gaps()),
        "span_us": round(metrics.trace_span_us, 1),
        "cycles_seen": metrics.cycles_seen,
        "completed_cycles": metrics.completed_cycles,
        "cycle_gaps": metrics.cycle_gaps,
        "late_cycles": metrics.late_cycles,
        "late_starts_by_scheduled_thread_at_intended_release": dict(sorted(metrics.late_by_thread.items(), key=lambda kv: -kv[1])),
        "response_time": _st(metrics.response),
        "cycles_finished_after_period": sum(1 for c in metrics.cycles if c.get("response_us") is not None
                                            and c["response_us"] > metrics.period_us),
        "priority_inversions": sum(1 for w in metrics.mutex_waits if w.inversion_us > 0),
        "longest_priority_inversion_us": round(max((w.inversion_us for w in metrics.mutex_waits), default=0.0), 1),
        "foreign_markers": metrics.foreign_markers,
        "edge_notes": metrics.edge_notes,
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
        "priority_inheritance": inh,
        "verdicts": [
            {"check": v.key, "limit": v.limit, "measured": round(v.measured, 2), "pass": v.passed}
            for v in verdicts
        ],
        "inversion_candidates": [
            {"at_us": round(w.start_us, 1),
             "wait_us": round(w.blocked_us if w.blocked_us is not None else w.total_us, 1),
             "kind": kind, "mutex": w.mutex_addr, "holder": w.holder,
             "holder_priorities": sorted(w.holder_prios), "trace_line": w.line_no,
             "inversion_us": round(w.inversion_us, 1), "holder_ready_us": round(w.holder_ready_us, 1),
             "ran_meanwhile": [{"thread": k, "us": round(v, 1),
                                "priorities": w.others_prio.get(k)} for k, v in who]}
            for w, who, kind in sorted(findings, key=lambda f: (-f[0].inversion_us, f[0].start_us))
        ],
        "pass": all(v.passed for v in verdicts),
    }


def inheritance_line(d: dict) -> str | None:
    inh = d.get("priority_inheritance")
    if not inh or not inh["blocks"]:
        return None
    unk = inh.get("holder_boost_unknown", 0)
    return (f"  priority inheritance: the holder was seen running at or above the target priority in "
            f"{inh['holder_ran_at_target_priority']} of {inh['blocks']} blocks"
            + (f" ({unk} blocks without enough priority evidence)" if unk else "")
            + f"; a lower priority thread other than "
            f"the holder ran in {inh['lower_priority_non_holder_ran']} of {inh['blocks']} blocks")


def platform_warning(d: dict) -> str | None:
    by = d.get("late_starts_by_scheduled_thread_at_intended_release") or {}
    if not d.get("late_cycles") or not by:
        return None
    top, n = next(iter(by.items()))
    return (f"  platform note: {d['late_cycles']} cycles started at least one period late; in {n} of them the "
            f"scheduled thread at the intended release time was {top}. Late starts are reported, and only limited "
            f"when the budget sets late_cycles_max or deadline_misses_max")


def wrap(line: str, width: int = 96) -> str:
    import textwrap
    if len(line) <= width:
        return line
    indent = " " * (len(line) - len(line.lstrip()) + 4)
    return "\n".join(textwrap.wrap(line, width=width, subsequent_indent=indent,
                                   break_long_words=False, break_on_hyphens=False))


def text(d: dict) -> str:
    lines = []
    if d.get("result") == "INVALID" and "target" not in d:
        lines.append("RESULT: INVALID INPUT: " + "; ".join(d["invalid"]))
        return "\n".join(lines)
    if d["synthetic_trace"]:
        lines.append("note: this trace is a synthetic fixture, not a capture from a QNX target")
    lines.append(f"target {d['target']}  QNX {d['qnx_release'] or '?'} {d['machine']}  "
                 f"{d['events']} events over {d['span_us'] / 1000:.1f} ms  "
                 f"{'wide events, priorities known' if d['wide_events_with_priorities'] else 'fast events, no priorities'}")
    for key in ("wake_latency", "start_lateness", "period_jitter", "cycle_elapsed", "response_time", "mutex_blocked", "post_unlock_dispatch"):
        s = d[key]
        lines.append(f"  {key:<21} n={s['count']:<5} p50={s['p50_us']:>8.1f} us  "
                     f"p95={s['p95_us']:>8.1f} us  p99={s['p99_us']:>8.1f} us  max={s['max_us']:>8.1f} us")
    lines.append(f"  cycles seen {d['cycles_seen']}, complete cycles {d['completed_cycles']}, "
                 f"cycle number gaps {d['cycle_gaps']}, late starts (start lateness >= period) {d['late_cycles']}, "
                 f"mutex waits {d['mutex_waits']}")
    if d.get("cycles_with_known_lateness"):
        lines.append(f"  cycles started without sleeping {d.get('cycles_started_without_sleeping', 0)} of "
                     f"{d['cycles_with_known_lateness']} (the target entered no blocked "
                     "state other than a mutex wait between the previous cycle start and this one, "
                     "from the thread states)")
    if d["mutex_waits"]:
        lines.append(f"  mutex {', '.join(d['mutex_addresses']) or 'address not seen'}, "
                     f"unlock call issued by {', '.join(d['mutex_holders']) or 'unknown'} (ownership inferred)")
    il = inheritance_line(d)
    if il:
        lines.append(il)
    pw = platform_warning(d)
    if pw:
        lines.append(pw)
    for e in d.get("edge_notes", []):
        lines.append(f"  note: {e}")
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
    pv = next((v for v in d["verdicts"] if v["check"] == "priority_inversion_max_us"), None)
    fmark = "FAIL" if pv is not None and not pv["pass"] else "note"
    if d.get("inversion_policy"):
        pol = d["inversion_policy"]
        lines.append("  " + pol.replace(" (priority_inversion_max_us)", "\n      (priority_inversion_max_us)"))
    if not d.get("lateness_checked", True):
        lines.append("  start lateness is not read: [events] lateness_in_d1 is false")
    if "deadline_us" in d and d.get("deadline_us") is not None:
        lines.append(f"  deadline {d['deadline_us']:g} us: {d.get('deadline_misses', 0)} late starts at or over it, "
                     f"{d.get('completion_misses', 0)} completions over it, largest overrun "
                     f"{d.get('max_overrun_us', 0):.1f} us")
    for inv in d["inversion_candidates"][:5]:
        kind = "priority inversion" if inv["kind"] == "inversion" else "priority inversion candidate"
        who = ", ".join(f"{w['thread']} ran {w['us']:.0f} us" +
                        (f" at priority {'/'.join(map(str, w['priorities']))}" if w['priorities'] else "")
                        for w in inv["ran_meanwhile"][:3])
        tag = "note"
        if inv["kind"] == "inversion" and pv is not None and inv["inversion_us"] > pv["limit"]:
            tag = "FAIL"
        inv_txt = f", inversion time {inv['inversion_us']:.0f} us" if inv["kind"] == "inversion" else ""
        lines.append(f"  [{tag}] {kind} at {inv['at_us'] / 1000:.2f} ms (trace line {inv['trace_line']}): "
                     f"blocked {inv['wait_us']:.0f} us on mutex {inv['mutex']} whose unlock call came from "
                     f"{inv['holder']} while {who}{inv_txt}")
    if len(d["inversion_candidates"]) > 5:
        lines.append(f"  ... and {len(d['inversion_candidates']) - 5} more")
    lines.append("")
    for pf in d.get("proven_failures", []):
        lines.append(f"  [FAIL] {pf}")
    lines.append("RESULT: PASS" if d["pass"] else "RESULT: FAIL")
    return "\n".join(wrap(l) for l in lines)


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
    for i, pf in enumerate(d.get("proven_failures", [])):
        cases.append(f'  <testcase classname="kevgate" name="proven_failure_{i + 1}">'
                     f'<failure message={quoteattr(pf)}/></testcase>')
    fails = sum(1 for v in d["verdicts"] if not v["pass"]) + len(d.get("proven_failures", []))
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name={quoteattr(suite)} '
            f'tests="{len(cases)}" failures="{fails}" errors="0">\n' + "\n".join(cases) + "\n</testsuite>\n")


def _bar_svg(values: list, limit: float | None, width: int = 640, height: int = 150,
             limit_kind: str = "", unit: str = "us") -> str:
    """Bars per sample with a y axis in the given unit, an x axis (sample order) and a labelled limit line."""
    if not values:
        return "<p>No samples.</p>"
    total = len(values)
    size = 1
    if len(values) > 400:
        size = -(-len(values) // 400)
        values = [max(values[i:i + size]) for i in range(0, len(values), size)]
    left, bottom, topm = 58, 22, 12
    top = max(max(values), limit or 0, 0) * 1.1 or 1.0
    low = min(min(values), 0)
    if low < 0:
        low *= 1.1
    rng = top - low
    ph = height - bottom - topm
    y_of = lambda v: topm + (top - v) / rng * ph
    n = len(values)
    pw = width - left - 10
    step = pw / n
    zero = y_of(0)
    bars = []
    for i, v in enumerate(values):
        yv = y_of(v)
        color = RED if limit is not None and v > limit else NAVY
        bars.append(f'<rect x="{left + i * step:.2f}" y="{min(yv, zero):.2f}" width="{max(step - 0.5, 0.5):.2f}" '
                    f'height="{abs(zero - yv):.2f}" fill="{color}"/>')
    axes = [f'<line x1="{left}" x2="{left}" y1="{topm}" y2="{height - bottom}" stroke="#555"/>',
            f'<line x1="{left}" x2="{width - 10}" y1="{zero:.2f}" y2="{zero:.2f}" stroke="#555"/>']
    for v in (top / 1.1, low / 1.1 if low < 0 else 0):
        axes.append(f'<text x="{left - 4}" y="{y_of(v) + 4:.2f}" font-size="10" text-anchor="end" fill="#555">{v:.0f}</text>')
    axes.append(f'<text x="12" y="{topm + ph / 2:.1f}" font-size="10" fill="#555" transform="rotate(-90 12 {topm + ph / 2:.1f})">{unit}</text>')
    axes.append(f'<text x="{left}" y="{height - 6}" font-size="10" fill="#555">1</text>')
    axes.append(f'<text x="{width - 10}" y="{height - 6}" font-size="10" text-anchor="end" fill="#555">{n} ({'samples' if size == 1 else 'bins of up to ' + str(size) + ' samples, each bar the maximum'}, sample order)</text>')
    line = ""
    if limit is not None:
        y = y_of(limit)
        line = (f'<line x1="{left}" x2="{width - 10}" y1="{y:.2f}" y2="{y:.2f}" stroke="{RED}" stroke-dasharray="4 3"/>'
                f'<text x="{left + 4}" y="{y - 3:.2f}" font-size="10" fill="{RED}" stroke="#fff" stroke-width="3" paint-order="stroke">'
                f'{limit_kind} limit {limit:g} {unit}</text>')
    return (f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" role="img">'
            + "".join(axes) + "".join(bars) + line + "</svg>")


def _pick_window(metrics, d, budget):
    """Window from the failing check: inversion -> longest inversion; mutex limit -> longest block;
    wake check failed or no cycles -> longest wakeup; then longest mutex block; then worst cycle."""
    failed = {v["check"] for v in d.get("verdicts", []) if not v["pass"]}
    waits = [w for w in metrics.mutex_waits if w.blocked_us is not None]
    wake_failed = bool(failed & {"wake_latency_p99_us", "wake_latency_p95_us", "wake_latency_max_us"})

    def block_window(w, why):
        return (w.start_us - 300, w.start_us + max(w.total_us, w.blocked_us) + 300, w, why)

    def wake_window():
        wt = getattr(metrics.wake_latency, "times", None) or []
        vals = metrics.wake_latency.values_us
        if wt and vals:
            i = max(range(min(len(vals), len(wt))), key=lambda k: vals[k])
            r, run = wt[i]
            return (r - 1200, run + 1500, None,
                    f"longest wakeup ({vals[i]:.0f} us, "
                    f"ready at {r / 1000:.2f} ms, running at {run / 1000:.2f} ms)")
        return None

    def cycle_window():
        done = [c for c in metrics.cycles if c.get("start_us") is not None]
        if not done:
            return None
        c = max(done, key=lambda c: (c.get("response_us") or 0, c.get("late_us") or 0))
        return (c["start_us"] - 1200, c["start_us"] + 1500, None, "cycle with the longest response time")

    if "priority_inversion_max_us" in failed and any(w.inversion_us > 0 for w in waits):
        return block_window(max(waits, key=lambda x: x.inversion_us),
                            "mutex block with the longest priority inversion")
    if waits and ("mutex_block_max_us" in failed or "unboosted_blocks_max" in failed):
        return block_window(max(waits, key=lambda x: x.blocked_us), "longest mutex block")
    if wake_failed or not metrics.cycles:
        got = wake_window()
        if got:
            return got
    if waits and (d.get("inversion_candidates") or not wake_failed):
        return block_window(max(waits, key=lambda x: x.blocked_us), "longest mutex block")
    for fn in (cycle_window, wake_window):
        got = fn()
        if got:
            return got
    if waits:
        return block_window(max(waits, key=lambda x: x.blocked_us), "longest mutex block")
    return (0, 2500, None, "start of trace")


def _timeline_svg(metrics, d, budget, pid: int, tid: int, holder_tid, width: int = 760):
    a, b, w, why = _pick_window(metrics, d, budget)
    rows = [(pid, tid, "control thread")]
    if holder_tid is not None:
        rows.append((pid, int(holder_tid), "lock holder"))
    seen = {(r[0], r[1]) for r in rows}
    busy = {}
    for s, e, p, t, pr in metrics.segments:
        if e > a and s < b:
            busy[(p, t)] = busy.get((p, t), 0) + min(e, b) - max(s, a)
    for (p, t), _ in sorted(busy.items(), key=lambda kv: -kv[1]):
        if (p, t) not in seen:
            seen.add((p, t))
            label = metrics.thread_labels.get((p, t), f"{p}/{t}")
            rows.append((p, t, label))
    prios = {}
    for s, e, p, t, pr in metrics.segments:
        if pr is not None and e > a and s < b:
            prios.setdefault((p, t), set()).add(pr)
    rh = 26
    footer = 16  # one line per caption under the rows, so captions never overlap
    height = 30 + rh * len(rows) + 30
    span = max(b - a, 1.0)
    x = lambda us: 230 + (us - a) / span * (width - 250)
    if w is not None and getattr(w, "slices", None):
        height += footer
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" role="img">']
    for i, (p, t, label) in enumerate(rows):
        y = 24 + i * rh
        pr = prios.get((p, t))
        ptxt = f" p{'/'.join(map(str, sorted(pr)))}" if pr else ""
        short = label if len(label) < 30 else label[:29] + "."
        out.append(f'<text x="4" y="{y + 15}" font-size="11" fill="{NAVY}">{html.escape(short)}{ptxt}</text>')
        out.append(f'<line x1="230" x2="{width - 20}" y1="{y + 18}" y2="{y + 18}" stroke="#ddd"/>')
        color = PALETTE[i % len(PALETTE)]
        for s, e, sp, st, _ in metrics.segments:
            if (sp, st) != (p, t) or e <= a or s >= b:
                continue
            x1, x2 = x(max(s, a)), x(min(e, b))
            out.append(f'<rect x="{x1:.1f}" y="{y + 4}" width="{max(x2 - x1, 0.6):.1f}" height="14" fill="{color}"/>')
    if w is not None:
        y = 24
        x1, x2 = x(w.start_us), x(w.start_us + w.blocked_us)
        out.append(f'<rect x="{x1:.1f}" y="{y + 2}" width="{max(x2 - x1, 0.6):.1f}" height="18" fill="none" stroke="{RED}" stroke-width="2"/>')
        out.append(f'<text x="230" y="{height - 8}" font-size="12" fill="{RED}">blocked on mutex {html.escape(w.mutex_addr or "?")}, '
                   f'unlock call from {html.escape(w.holder or "?")}, trace line {w.line_no}</text>')
    for c in metrics.cycles:
        if a <= c["start_us"] <= b:
            xx = x(c["start_us"])
            out.append(f'<line x1="{xx:.1f}" x2="{xx:.1f}" y1="18" y2="{24 + rh * len(rows)}" stroke="{GREY}" stroke-dasharray="3 3"/>')
    if w is not None and getattr(w, "slices", None):
        hkey = " ".join((w.holder or "").split()[:1])
        hidx = next((i for i, (p, t, _) in enumerate(rows) if f"{p}/{t}" == hkey), None)
        for s0, e0, runner, _n, hready, inv in w.slices:
            if e0 <= a or s0 >= b:
                continue
            x1, x2 = x(max(s0, a)), x(min(e0, b))
            # only while the holder is ready and another thread is running
            if hready and hidx is not None and runner != (rows[hidx][0], rows[hidx][1]):
                yh = 24 + hidx * rh
                out.append(f'<rect class="holder-ready" x="{x1:.1f}" y="{yh + 18:.1f}" width="{max(x2 - x1, 0.6):.1f}" height="4" fill="{NAVY}" opacity="0.45"/>')
            if inv:
                out.append(f'<rect class="inversion" x="{x1:.1f}" y="22" width="{max(x2 - x1, 0.6):.1f}" height="{rh * len(rows)}" fill="{RED}" opacity="0.22"/>')
        legend = "pale red band: priority inversion time"
        if hidx is not None:
            legend += "; blue bar under the lock holder row: holder ready but not running"
        ly = height - 8 - (footer if w is not None else 0)
        out.append(f'<text x="4" y="{ly}" font-size="10" fill="#555">{legend}</text>')
    out.append(f'<text x="230" y="14" font-size="11" fill="#555">{a / 1000:.3f} ms</text>')
    out.append(f'<text x="{width - 90}" y="14" font-size="11" fill="#555">{b / 1000:.3f} ms</text>')
    out.append("</svg>")
    return "".join(out), why


_CSS = f"""
body{{font-family:system-ui,Segoe UI,Arial,sans-serif;color:#1a1a1a;background:#fff;margin:2rem auto;max-width:820px;padding:0 1rem}}
h1{{color:{NAVY};margin-bottom:.2rem}} h2{{color:{NAVY};font-size:1.05rem;margin-top:1.6rem}}
.verdict{{display:inline-block;padding:.3rem .8rem;color:#fff;font-weight:700;border-radius:4px}}
table{{border-collapse:collapse;width:100%}} td,th{{border-bottom:1px solid #ddd;padding:.35rem;text-align:left}}
th{{color:{NAVY}}} .pass{{color:{NAVY};font-weight:700}} .fail{{color:{RED};font-weight:700}}
.note{{border-left:4px solid {RED};padding-left:.6rem}} .meta{{color:#555}}
"""


def html_invalid(d: dict, title: str) -> str:
    items = "".join(f"<li>{html.escape(p)}</li>" for p in d["invalid"])
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="author" content="John K">'
            f'<title>{html.escape(title)}</title><style>{_CSS}</style></head><body><h1>kevgate timing report</h1>'
            f'<p><span class="verdict" style="background:{RED}">{html.escape(d.get("result") if d.get("result") in ("INVALID", "CONFIG ERROR") else "INVALID")}</span></p><ul>{items}</ul></body></html>\n')


def html_report(d: dict, metrics, budget: dict, title: str, trace=None, pid: int = 0, tid: int = 0) -> str:
    lim = budget["budget"]
    res = d.get("result", "PASS" if d["pass"] else "FAIL")
    ok = res == "PASS"
    resp_lim = lim.get("deadline_us", lim.get("period_us"))
    resp_lbl = "the deadline" if "deadline_us" in lim else "one period"
    rows = "".join(
        f"<tr><td>{html.escape(v['check'])}</td><td>{v['measured']:.1f}</td><td>{v['limit']:.1f}</td>"
        f"<td class=\"{'pass' if v['pass'] else 'fail'}\">{'PASS' if v['pass'] else 'FAIL'}</td></tr>"
        for v in d["verdicts"])
    inv = "".join(
        f"<li>{'Priority inversion' if i['kind'] == 'inversion' else 'Priority inversion candidate'}: at "
        f"{i['at_us'] / 1000:.2f} ms (trace line {i['trace_line']}) the target was blocked "
        f"{i['wait_us']:.0f} us on mutex {html.escape(i['mutex'] or '?')}, unlock call from {html.escape(i['holder'] or '?')}. Ran meanwhile: "
        + ", ".join(f"{html.escape(w['thread'])} ({w['us']:.0f} us"
                    + (f", priority {'/'.join(map(str, w['priorities']))}" if w.get('priorities') else "") + ")"
                    for w in i["ran_meanwhile"][:4])
        + (f". Holder priority {'/'.join(map(str, i['holder_priorities']))}" if i.get("holder_priorities") else "")
        + (f". Inversion time {i['inversion_us']:.0f} us" if i.get("kind") == "inversion" else "") + "</li>"
        for i in d["inversion_candidates"][:20]) or "<li>None found.</li>"
    invalid = "".join(f"<li>{html.escape(p)}</li>" for p in d.get("invalid", []))
    if invalid:
        rows = ""  # no PASS rows under an INVALID badge
    note = ("<p class=\"note\">This report was built from a synthetic fixture trace, not a capture "
            "from a QNX target.</p>" if d["synthetic_trace"] else "")
    if invalid:
        note += f"<p class=\"note\">Invalid trace:</p><ul>{invalid}</ul>"
    il = inheritance_line(d)
    if il:
        note += f"<p class=\"meta\">{html.escape(il.strip())}</p>"
    proven = ""
    if d.get("proven_failures") and not invalid:
        proven = ("<p class=\"note\">Failures already proven by unfinished measurements:</p><ul>"
                  + "".join(f"<li class=\"fail\">{html.escape(pf)}</li>" for pf in d["proven_failures"]) + "</ul>")
    dl_line = ""
    if d.get("deadline_us") is not None and not invalid:
        dl_line = (f"<p class=\"meta\">Deadline {d['deadline_us']:g} us: {d.get('deadline_misses', 0)} late starts "
                   f"at or over it, {d.get('completion_misses', 0)} completions over it, largest overrun "
                   f"{d.get('max_overrun_us', 0):.1f} us.</p>")
    holder_tid = budget.get("target", {}).get("lock_holder_tid")
    timeline, why = _timeline_svg(metrics, d, budget, pid, tid, holder_tid) if pid else ("", "")
    late = d["late_cycles"]
    by = "".join(f"<tr><td>{html.escape(k)}</td><td>{v}</td></tr>"
                 for k, v in d["late_starts_by_scheduled_thread_at_intended_release"].items())
    limited = any(k in lim for k in ("late_cycles_max", "deadline_misses_max", "start_lateness_p99_us"))
    late_note = "" if limited else " (not limited by this budget)"
    coverage = (f"<tr><td>cycle start markers seen</td><td>{d['cycles_seen']}</td></tr>"
                f"<tr><td>complete cycles</td><td>{d['completed_cycles']}</td></tr>"
                f"<tr><td>wake latency samples</td><td>{d['wake_latency']['count']}</td></tr>"
                f"<tr><td>cycle elapsed samples</td><td>{d['cycle_elapsed']['count']}</td></tr>"
                f"<tr><td>markers from another thread (ignored)</td><td>{d['foreign_markers']}</td></tr>")
    integrity = (f"<tr><td>CPUs in trace</td><td>{d['cpu_count']}</td></tr>"
                 f"<tr><td>lines that could not be parsed</td><td>{d['unparsed_lines']}</td></tr>"
                 f"<tr><td>CONTROL BUFFER sequence gaps</td><td>{d['buffer_sequence_gaps']}</td></tr>"
                 f"<tr><td>events</td><td>{d['events']}</td></tr>"
                 f"<tr><td>priorities recorded (wide events)</td><td>{'yes' if d['wide_events_with_priorities'] else 'no'}</td></tr>")
    deadlines = (f"<tr><td>late starts (at least one period late){late_note}</td><td>{late}</td></tr>"
                 f"<tr><td>start lateness p50 / p99 / max (us)</td><td>{d['start_lateness']['p50_us']:.0f} / "
                 f"{d['start_lateness']['p99_us']:.0f} / {d['start_lateness']['max_us']:.0f}</td></tr>"
                 f"<tr><td>gaps in cycle numbers</td><td>{d['cycle_gaps']}</td></tr>"
                 f"<tr><td>response time p99 / max (us), intended release to cycle end</td><td>"
                 f"{d['response_time']['p99_us']:.0f} / {d['response_time']['max_us']:.0f}</td></tr>"
                 f"<tr><td>cycles finished more than one period after the intended release</td>"
                 f"<td>{d['cycles_finished_after_period']}</td></tr>")
    heading = "Priority inversions" if d.get("inversion_mode") == "priority" else "Priority inversion candidates"
    wake_lim = lim.get("wake_latency_max_us", lim.get("wake_latency_p99_us", lim.get("wake_latency_p95_us")))
    wake_lbl = "max" if "wake_latency_max_us" in lim else ("p99" if "wake_latency_p99_us" in lim else "p95")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="author" content="John K"><title>{html.escape(title)}</title>
<style>{_CSS}</style></head><body>
<h1>kevgate timing report</h1>
<p class="meta">{html.escape(d['target'])} | QNX {html.escape(d['qnx_release'] or '?')} {html.escape(d['machine'])} |
{d['events']} events over {d['span_us'] / 1000:.1f} ms | {d['cycles_seen']} cycles</p>
<p><span class="verdict" style="background:{NAVY if ok else RED}">{res}</span>{' <span class="meta">late starts are not limited by this budget</span>' if ok and not limited else ''}</p>{note}
<h2>Budget checks</h2><table><tr><th>Check</th><th>Measured</th><th>Limit</th><th>Result</th></tr>{rows}</table>{proven}{dl_line}
<h2>Scheduling timeline around the {html.escape(why)}</h2>
<p class="meta">Bars show reconstructed scheduled intervals: time a thread was running. Labels show the thread priority when the trace records it. Dashed lines are cycle starts. The red box is the blocked interval.</p>
{timeline}
<h2>Late starts (at least one period late){late_note}</h2><table>{deadlines}</table>
<h3>Scheduled thread at the intended release time, for each late start</h3><table>{by or '<tr><td>None.</td></tr>'}</table>
<h2>Sample coverage</h2><table>{coverage}</table>
<h2>Trace integrity</h2><table>{integrity}</table>
<h2>Wake latency per wakeup (us), dashed line is the {wake_lbl} limit</h2>
{_bar_svg(metrics.wake_latency.values_us, wake_lim, limit_kind=wake_lbl)}
<h2>Cycle start lateness per cycle (us), dashed line is one period</h2>
{_bar_svg(metrics.start_lateness.values_us, lim.get('period_us'), limit_kind="one period")}
<h2>Response time per cycle, intended release to cycle end (us), dashed line is {resp_lbl}</h2>
{_bar_svg([c['response_us'] for c in metrics.cycles if c.get('response_us') is not None], resp_lim, limit_kind=resp_lbl)}
<h2>{heading}</h2><p>{html.escape(d.get("inversion_policy", ""))}. Findings are sorted by inversion time, longest first.</p><ul>{inv}</ul>
</body></html>
"""
