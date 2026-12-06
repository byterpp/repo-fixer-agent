"""Self-contained HTML report: summary table plus the full trajectory of every task (tool calls, reviews, diff)."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

CSS = """
body{font:14px/1.5 system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#1d1d1f;background:#fafafa}
h1{font-size:1.5rem;margin-bottom:.2rem} .muted{color:#6e6e73}
.cards{display:flex;gap:1rem;margin:1rem 0 1.5rem;flex-wrap:wrap}
.card{background:#fff;border:1px solid #e5e5ea;border-radius:10px;padding:.8rem 1.1rem;min-width:130px}
.card b{display:block;font-size:1.5rem}
table{border-collapse:collapse;width:100%;background:#fff;border:1px solid #e5e5ea;border-radius:10px;overflow:hidden}
th,td{padding:.45rem .7rem;text-align:left;border-bottom:1px solid #f0f0f3} th{background:#f5f5f7;font-weight:600}
.ok{color:#1a7f37;font-weight:600} .bad{color:#c62828;font-weight:600}
details{background:#fff;border:1px solid #e5e5ea;border-radius:10px;margin:.7rem 0;padding:.6rem 1rem}
summary{cursor:pointer;font-weight:600}
pre{background:#f5f5f7;padding:.6rem;border-radius:6px;overflow-x:auto;font-size:12px;white-space:pre-wrap}
.ev{border-left:3px solid #d2d2d7;padding:.2rem .7rem;margin:.4rem 0}
.ev.tool{border-color:#0a84ff} .ev.err{border-color:#c62828} .ev.review{border-color:#af52de} .ev.submit{border-color:#1a7f37}
.add{color:#1a7f37} .del{color:#c62828}
"""


def _diff_html(diff: str) -> str:
    lines = []
    for line in diff.splitlines():
        cls = "add" if line.startswith("+") and not line.startswith("+++") else \
              "del" if line.startswith("-") and not line.startswith("---") else ""
        lines.append(f'<span class="{cls}">{escape(line)}</span>' if cls else escape(line))
    return "<pre>" + "\n".join(lines) + "</pre>" if lines else "<p class='muted'>(no changes)</p>"


def _event_html(ev: dict) -> str:
    kind = ev.get("type")
    if kind == "tool":
        cls = "ev err" if ev.get("error") else "ev tool"
        args = escape(json.dumps(ev.get("args", {}), ensure_ascii=False)[:400])
        return (f'<div class="{cls}"><b>{escape(ev["name"])}</b> <span class="muted">{args}</span>'
                f'<pre>{escape(ev.get("output", "")[:1500])}</pre></div>')
    if kind == "llm":
        text = ev.get("content", "").strip()
        return f'<div class="ev"><span class="muted">model ({ev.get("seconds", 0)}s):</span> {escape(text[:600])}</div>' \
            if text else ""
    if kind == "review":
        verdict = "APPROVED" if ev.get("approve") else "CHANGES REQUESTED"
        extra = f" <i>{escape(ev['error'])}</i>" if ev.get("error") else ""
        return f'<div class="ev review"><b>Reviewer: {verdict}</b>{extra}<br>{escape(ev.get("feedback", ""))}</div>'
    if kind == "submit":
        return f'<div class="ev submit"><b>submit</b> {escape(ev.get("summary", ""))}</div>'
    if kind == "stop":
        return f'<div class="ev err"><b>stopped:</b> {escape(ev.get("reason", ""))}</div>'
    return ""


def render(results_file: str | Path) -> Path:
    data = json.loads(Path(results_file).read_text(encoding="utf-8"))
    s, results = data["summary"], data["results"]
    reviewer = s["reviewer"] or "none"
    cards = [("solved", f"{s['solved']}/{s['total']}"), ("avg tool calls", s["avg_tool_calls"]),
             ("tokens", f"{s['total_tokens']:,}"), ("time", f"{s['total_seconds'] / 60:.1f} min"),
             ("reviewer rejections", s["rejected_by_reviewer"]), ("test tampering", s["tampered_with_tests"])]
    rows = "".join(
        f"<tr><td>{escape(r['task'])}</td><td>{escape(r['difficulty'])}</td>"
        f"<td class='{'ok' if r['solved'] else 'bad'}'>{'solved' if r['solved'] else 'failed'}</td>"
        f"<td>{r['rounds']}</td><td>{r['tool_calls']}</td><td>{r['input_tokens'] + r['output_tokens']:,}</td>"
        f"<td>{r['seconds']}s</td></tr>" for r in results)
    details = "".join(
        f"<details><summary>{'✅' if r['solved'] else '❌'} {escape(r['task'])}: {escape(r['title'])}</summary>"
        + (f"<p class='bad'>Error: {escape(r['error'])}</p>" if r.get("error") else "")
        + "<h4>Final patch</h4>" + _diff_html(r["diff"])
        + "<h4>Trajectory</h4>" + "".join(_event_html(e) for e in r["trace"])
        + "<h4>Hidden test verification</h4><pre>" + escape(r["verify_output"][-2000:]) + "</pre></details>"
        for r in results)
    html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>fixagent: {escape(s['model'])}</title><style>{CSS}</style></head><body>
<h1>fixagent benchmark</h1><p class="muted">coder: <b>{escape(s['model'])}</b> · reviewer: <b>{escape(reviewer)}</b></p>
<div class="cards">{''.join(f'<div class="card"><span class="muted">{k}</span><b>{v}</b></div>' for k, v in cards)}</div>
<table><tr><th>task</th><th>difficulty</th><th>result</th><th>rounds</th><th>tool calls</th><th>tokens</th><th>time</th></tr>
{rows}</table><h2>Trajectories</h2>{details}</body></html>"""
    out = Path(results_file).with_name("report.html")
    out.write_text(html, encoding="utf-8")
    return out


def compare(results_files: list[str | Path]) -> str:
    """Markdown table comparing several benchmark runs (e.g. different models, with/without reviewer)."""
    lines = ["| coder | reviewer | solved | avg tool calls | tokens | time |", "|---|---|---|---|---|---|"]
    for f in results_files:
        s = json.loads(Path(f).read_text(encoding="utf-8"))["summary"]
        lines.append(f"| {s['model']} | {s['reviewer'] or '-'} | {s['solved']}/{s['total']} | {s['avg_tool_calls']} | "
                     f"{s['total_tokens']:,} | {s['total_seconds'] / 60:.1f} min |")
    return "\n".join(lines)
