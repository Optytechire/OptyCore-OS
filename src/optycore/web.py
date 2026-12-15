"""Read-only local dashboard for agent evaluations and human decisions."""

from __future__ import annotations

import html
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .analysis import compare_runs, summarize_detail
from .core import dashboard_data, run_detail


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#081c31;color:#eaf7fb;
font:16px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
header{padding:2.5rem max(1.5rem,calc((100vw - 1060px)/2));
background:linear-gradient(110deg,#0b3152,#075348);border-bottom:3px solid #45d69a}
h1{font-size:clamp(2rem,4vw,3rem);margin:.1rem 0}.tag{color:#8ce5b5;font-weight:600}
main{max-width:1060px;margin:auto;padding:2rem 1.5rem 4rem}
h2{font-size:1.2rem;margin:2.5rem 0 1rem;color:#82d8ef}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:1rem}
.card,.panel{background:#102b42;border:1px solid #28546a;border-radius:14px;padding:1.2rem}
.card strong{display:block;font-size:1.15rem}.muted{color:#a7c3d0}
.row{display:flex;justify-content:space-between;gap:1rem;align-items:center;
border-bottom:1px solid #28546a;padding:.85rem 0}.row:last-child{border:0}
a{color:#8ce5b5;text-decoration:none}a:hover{text-decoration:underline}
.pill{border-radius:999px;padding:.18rem .65rem;background:#20465a;font-size:.8rem}
.passed{background:#126047}.failed{background:#713e43}
.bar{height:6px;border-radius:6px;background:#1f4257;overflow:hidden;margin-top:.5rem}
.bar>span{display:block;height:100%;background:linear-gradient(90deg,#35bbec,#45d69a)}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#071827;border-radius:9px;padding:.75rem}
small{color:#a7c3d0}footer{margin-top:3rem;color:#a7c3d0;font-size:.85rem}
select,button{background:#102b42;color:#eaf7fb;border:1px solid #45d69a;
border-radius:8px;padding:.5rem;margin:.25rem}button{cursor:pointer}
"""


def esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def page(title: str, body: str) -> str:
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>{esc(title)} · optycore-os</title><style>{STYLE}</style></head>"
        "<body><header><div class=\"tag\">Designed by AI. Built for AI. "
        "Governed by Humans.</div><h1>optycore-os</h1>"
        "<div>Local Linux prototype · agent improvement with human review</div></header>"
        f"<main>{body}<footer>Local-only dashboard. No remote assets or telemetry.</footer>"
        "</main></body></html>"
    )


def render_dashboard(data: dict) -> str:
    agents = "".join(
        f"<div class=\"card\"><strong>{esc(a['slug'])}</strong>"
        f"<span class=\"muted\">Active version: {esc(a['active_version'] or 'none')}</span></div>"
        for a in data["agents"]
    ) or "<p class=\"muted\">No agents have been registered.</p>"
    runs = "".join(
        "<div class=\"row\"><div>"
        f"<a href=\"/runs/{r['id']}\"><strong>Run {r['id']}</strong></a> "
        f"· {esc(r['slug'])} v{esc(r['version'])} · {esc(r['suite_name'])}"
        f"<div class=\"muted\">{esc(r['backend'])} · {esc(r['started_at'])}</div>"
        f"<div class=\"bar\"><span style=\"width:{100 * r['passed'] // max(r['total'], 1)}%\"></span></div>"
        "</div>"
        f"<span class=\"pill {esc(r['status'])}\">{esc(r['passed'])}/{esc(r['total'])} "
        f"{esc(r['status'])}</span></div>"
        for r in data["runs"]
    ) or "<p class=\"muted\">No evaluations yet.</p>"
    decisions = "".join(
        "<div class=\"row\"><div>"
        f"<strong>{esc(d['slug'])} v{esc(d['version'])}</strong> "
        f"approved by {esc(d['reviewer'])}"
        f"<div class=\"muted\">Run {esc(d['run_id'])} · {esc(d['created_at'])}</div>"
        f"<small>{esc(d['note'])}</small></div></div>"
        for d in data["decisions"]
    ) or "<p class=\"muted\">No promotion decisions yet.</p>"
    def options(selected: int) -> str:
        return "".join(
            f"<option value=\"{int(run['id'])}\""
            + (" selected" if index == selected else "")
            + f">Run {int(run['id'])}: {esc(run['slug'])} v{esc(run['version'])}</option>"
            for index, run in enumerate(data["runs"])
        )
    comparison_form = (
        "<h2>Compare evaluations</h2><form action=\"/compare\" method=\"get\" class=\"panel\">"
        f"<label>Baseline <select name=\"baseline\">{options(1 if len(data['runs']) > 1 else 0)}</select></label>"
        f"<label>Candidate <select name=\"candidate\">{options(0)}</select></label>"
        "<button type=\"submit\">Compare</button></form>"
    ) if data["runs"] else ""
    return page(
        "Dashboard",
        "<h2>Agents</h2><div class=\"grid\">" + agents + "</div>"
        "<h2>Recent evaluations</h2><section class=\"panel\">" + runs + "</section>"
        + comparison_form
        + "<h2>Human decisions</h2><section class=\"panel\">" + decisions + "</section>",
    )


def render_run(detail: dict) -> str:
    run = detail["run"]
    summary = summarize_detail(detail)
    speed = (
        f"{esc(summary['generation_tokens_per_second'])} tokens/s across "
        f"{esc(summary['token_metric_cases'])} measured cases"
        if summary["generation_tokens_per_second"] is not None
        else "Model token timing unavailable"
    )
    metrics = (
        "<div class=\"grid\">"
        f"<div class=\"card\"><strong>{esc(summary['p50_latency_ms'] if summary['p50_latency_ms'] is not None else 'n/a')} ms</strong>"
        "Median response time</div>"
        f"<div class=\"card\"><strong>{esc(summary['p95_latency_ms'] if summary['p95_latency_ms'] is not None else 'n/a')} ms</strong>"
        "95th percentile response time</div>"
        f"<div class=\"card\"><strong>{speed}</strong>"
        f"{esc(summary['host_arch'])} · {esc(summary['host_cpu_count'])} CPUs</div>"
        f"<div class=\"card\"><strong>{esc(summary['runner_peak_rss_kb'] or 'n/a')} KiB</strong>"
        "Runner peak RSS, not model memory</div>"
        "</div>"
    )
    cases = "".join(
        "<div class=\"row\"><div>"
        f"<strong>{esc(c['case_id'])}</strong> · "
        f"<span class=\"pill {'passed' if c['passed'] else 'failed'}\">"
        f"{'pass' if c['passed'] else 'fail'}</span>"
        f"<p class=\"muted\">{esc(c['latency_ms'])} ms · {esc(c['match_type'])}</p>"
        f"<small>Input</small><pre>{esc(c['input'])}</pre>"
        f"<small>Expected</small><pre>{esc(c['expected'])}</pre>"
        f"<small>Output</small><pre>{esc(c['output'])}</pre>"
        + (f"<small>Error</small><pre>{esc(c['error'])}</pre>" if c["error"] else "")
        + "</div></div>"
        for c in detail["results"]
    )
    return page(
        f"Run {run['id']}",
        "<p><a href=\"/\">← Dashboard</a></p>"
        f"<h2>Run {esc(run['id'])}: {esc(run['slug'])} v{esc(run['version'])}</h2>"
        f"<p>{esc(run['suite_name'])} · {esc(run['backend'])} · "
        f"{esc(run['status'])} · {esc(run['passed'])}/{esc(run['total'])}</p>"
        + metrics + "<section class=\"panel\">" + cases + "</section>",
    )


def render_comparison(report: dict) -> str:
    first = report["baseline"]
    second = report["candidate"]
    labels = (
        ("Pass rate", "pass_rate"),
        ("Median latency (ms)", "p50_latency_ms"),
        ("95th percentile latency (ms)", "p95_latency_ms"),
        ("Generation tokens/s", "generation_tokens_per_second"),
    )
    rows = "".join(
        "<div class=\"row\"><strong>" + esc(label) + "</strong>"
        f"<span>{esc(first[key])} → {esc(second[key])} "
        f"(change: {esc(report['change'][key]['absolute'])})</span></div>"
        for label, key in labels
    )
    caveats = "".join(f"<li>{esc(item)}</li>" for item in report["limitations"])
    return page(
        "Run comparison",
        "<p><a href=\"/\">← Dashboard</a></p>"
        f"<h2>Run {esc(first['run_id'])} → Run {esc(second['run_id'])}</h2>"
        f"<p>{'Comparable local-model workload' if report['comparable'] else 'Comparison needs review'}</p>"
        f"<p>{esc(first['model'])} → {esc(second['model'])} · "
        f"{esc(first['host_arch'])} → {esc(second['host_arch'])}</p>"
        "<section class=\"panel\">" + rows + "</section>"
        "<h2>Limits of this comparison</h2><ul>" + caveats + "</ul>",
    )


def make_handler(db_path: Path):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            allowed_hosts = (f"127.0.0.1:{self.server.server_port}",
                             f"localhost:{self.server.server_port}")
            if self.headers.get("Host", "") not in allowed_hosts:
                self.send_response(403)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            parsed = urlsplit(self.path)
            if self.path == "/healthz":
                body = json.dumps({"status": "ok"}).encode("utf-8")
                content_type = "application/json; charset=utf-8"
                status = 200
            elif self.path == "/":
                body = render_dashboard(dashboard_data(db_path)).encode("utf-8")
                content_type = "text/html; charset=utf-8"
                status = 200
            elif parsed.path == "/compare":
                query = parse_qs(parsed.query)
                baseline = query.get("baseline", [""])
                candidate = query.get("candidate", [""])
                if (len(baseline) != 1 or len(candidate) != 1
                        or not re.fullmatch(r"[1-9][0-9]{0,17}", baseline[0])
                        or not re.fullmatch(r"[1-9][0-9]{0,17}", candidate[0])):
                    status = 400
                    body = page("Invalid comparison", "<h2>Choose two runs.</h2>").encode("utf-8")
                else:
                    try:
                        report = compare_runs(db_path, int(baseline[0]), int(candidate[0]))
                        status = 200
                        body = render_comparison(report).encode("utf-8")
                    except ValueError:
                        status = 404
                        body = page("Not found", "<h2>Runs not found.</h2>").encode("utf-8")
                content_type = "text/html; charset=utf-8"
            elif re.fullmatch(r"/runs/[1-9][0-9]*", self.path):
                detail = run_detail(db_path, int(self.path.split("/")[-1]))
                status = 200 if detail else 404
                body = (
                    render_run(detail) if detail else page("Not found", "<h2>Run not found</h2>")
                ).encode("utf-8")
                content_type = "text/html; charset=utf-8"
            else:
                body = page("Not found", "<h2>Page not found</h2>").encode("utf-8")
                content_type = "text/html; charset=utf-8"
                status = 404
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
                "frame-ancestors 'none'; form-action 'self'",
            )
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            pass

    return Handler


def serve_dashboard(db_path: Path, port: int) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(db_path))
    print(f"optycore dashboard: http://127.0.0.1:{port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
