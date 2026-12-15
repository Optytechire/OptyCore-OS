"""Loopback operator API and a small no-dependency Desktop/Server client."""

from __future__ import annotations

import hmac
import json
import os
import re
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .workflow import approve, cancel, detail, list_tasks, submit
from .desktop import add_agent, agents, history, list_folder, make_folder, send_message


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>OptyCore OS control</title><style>
*{box-sizing:border-box}body{margin:0;background:#081d3b;color:#e8f7f8;font:16px/1.5 system-ui}
header{background:linear-gradient(100deg,#0b3152,#075348);padding:2rem max(1rem,calc((100vw - 900px)/2));border-bottom:3px solid #4ade80}
main{max-width:900px;margin:auto;padding:2rem 1rem}h1{margin:.1rem 0}small{color:#abd2df}
section{background:#102b42;border:1px solid #28546a;border-radius:12px;padding:1rem;margin:1rem 0}
input,textarea,button,select{font:inherit;background:#071e32;color:#e8f7f8;border:1px solid #4ade80;border-radius:6px;padding:.5rem;margin:.25rem 0}
input,textarea,select{width:100%}textarea{min-height:6rem}button{cursor:pointer;margin-right:.5rem}
pre{white-space:pre-wrap;overflow-wrap:anywhere}a{color:#8ce5b5}
</style></head><body><header><small>Designed by AI. Built for AI. Governed by Humans.</small>
<h1>OptyCore OS</h1><div>Human control · local agent workflow</div></header><main>
<section><label>Operator token<input id="token" type="password" autocomplete="off"></label>
<button id="connect">Connect</button><small>Token stays in this page's memory.</small></section>
<section><h2>New task</h2><textarea id="instruction" placeholder="Describe a bounded task"></textarea>
<label>Provider<select id="provider"><option>fixture</option><option>llama_cpp</option><option>openai_compatible</option></select></label>
<input id="endpoint" placeholder="Provider origin, e.g. http://127.0.0.1:8080">
<input id="model" placeholder="Model identifier" value="fixture">
<input id="keyenv" placeholder="Remote key variable name, e.g. OPTYCORE_REMOTE_API_KEY">
<button id="submit">Submit</button></section><section><h2>Tasks</h2><div id="tasks">Connect to load tasks.</div></section>
<section><h2>Selected task</h2><div id="selected"></div></section><small>No remote assets or telemetry. Server listens on loopback only.</small></main>
<script>
let token='', selected='';
const $=id=>document.getElementById(id);
async function api(path,method='GET',body){const r=await fetch(path,{method,headers:{'Authorization':'Bearer '+token,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});const d=await r.json();if(!r.ok)throw Error(d.error||r.status);return d}
function node(tag,text){const e=document.createElement(tag);e.textContent=text;return e}
async function refresh(){if(!token)return;try{const d=await api('/api/tasks');$('tasks').replaceChildren();for(const t of d.tasks){const b=node('button',t.status+' · '+t.id.slice(0,8));b.onclick=()=>{selected=t.id;show()};$('tasks').append(b)}if(selected)await show()}catch(e){$('tasks').textContent=e.message}}
async function show(){try{const d=await api('/api/tasks/'+selected);$('selected').replaceChildren(node('pre',JSON.stringify(d,null,2)));if(d.status==='awaiting_approval'){const b=node('button','Approve draft');b.onclick=async()=>{const reviewer=prompt('Reviewer name');if(!reviewer)return;try{await api('/api/tasks/'+selected+'/approve','POST',{reviewer});refresh()}catch(e){alert(e.message)}};$('selected').append(b)}if(['queued','running','awaiting_approval'].includes(d.status)){const b=node('button','Cancel');b.onclick=async()=>{try{await api('/api/tasks/'+selected+'/cancel','POST',{});refresh()}catch(e){alert(e.message)}};$('selected').append(b)}}catch(e){$('selected').textContent=e.message}}
$('connect').onclick=()=>{token=$('token').value;$('token').value='';refresh()};
$('submit').onclick=async()=>{try{const body={instruction:$('instruction').value,provider_kind:$('provider').value,endpoint:$('endpoint').value,model:$('model').value,api_key_env:$('keyenv').value||null,idempotency_key:crypto.randomUUID()};const d=await api('/api/tasks','POST',body);selected=d.task_id;refresh()}catch(e){alert(e.message)}};
setInterval(refresh,2000);
</script></body></html>"""

CONTROL_PAGE = PAGE
DESKTOP_PAGE = files("optycore").joinpath("desktop.html").read_text(encoding="utf-8")


def create_server(path: Path, port: int, token: str, *, desktop_mode: bool = False) -> ThreadingHTTPServer:
    if not 0 <= port <= 65535:
        raise ValueError("Port must be 0–65535.")
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", token):
        raise ValueError("Operator token must be 32–256 URL-safe characters.")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            # Request paths may contain private task IDs; do not log them.
            return

        def _json(self, status: int, data: dict) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _host_ok(self) -> bool:
            allowed = (f"127.0.0.1:{self.server.server_port}",
                       f"localhost:{self.server.server_port}")
            if self.headers.get("Host", "") in allowed:
                return True
            self._json(403, {"error": "Only loopback host names are accepted."})
            return False

        def _auth(self) -> bool:
            value = self.headers.get("Authorization", "")
            local = self.headers.get("X-Optycore-Token", "")
            origin = self.headers.get("Origin", "")
            allowed = (f"http://127.0.0.1:{self.server.server_port}",
                       f"http://localhost:{self.server.server_port}")
            if origin and origin not in allowed:
                self._json(403, {"error": "Cross-origin requests are blocked."})
                return False
            if hmac.compare_digest(value, "Bearer " + token) or hmac.compare_digest(local, token):
                return True
            self._json(401, {"error": "Operator token required."})
            return False

        def _body(self) -> dict:
            if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                raise ValueError("JSON content type is required.")
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 64 * 1024:
                raise ValueError("JSON request must be 1–65,536 bytes.")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("JSON request must be an object.")
            return data

        def do_GET(self):
            if not self._host_ok():
                return
            route = urlsplit(self.path)
            if route.path == "/" and not route.query:
                # The manually configured control token must never be returned to an
                # unauthenticated client. Automatic Desktop mode is single-user only.
                page = (DESKTOP_PAGE.replace("'__OPTYCORE_TOKEN__'", json.dumps(token))
                        if desktop_mode else CONTROL_PAGE)
                raw = page.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if not self._auth():
                return
            if route.path in ("/api/files", "/api/apps/search", "/api/apps/plan"):
                try:
                    query = parse_qs(route.query, strict_parsing=True)
                    if route.path == "/api/files" and set(query) == {"path"}:
                        self._json(200, list_folder(Path.home(), query["path"][0]))
                    elif route.path == "/api/apps/search" and set(query) == {"q"}:
                        from .apps import search
                        self._json(200, {"packages": search(query["q"][0])})
                    elif route.path == "/api/apps/plan" and set(query) == {"package"}:
                        from .apps import plan
                        self._json(200, {"plan": plan(query["package"][0])})
                    else:
                        raise ValueError("Invalid query.")
                except (ValueError, KeyError) as exc:
                    self._json(400, {"error": str(exc)})
                return
            if route.query:
                self._json(400, {"error": "Query strings are not supported."})
                return
            if route.path == "/api/agents":
                self._json(200, {"agents": agents(path)})
                return
            if route.path == "/api/actions":
                from .actions import list_actions

                self._json(200, {"actions": list_actions(path)})
                return
            if route.path == "/api/chat":
                self._json(200, {"messages": history(path)})
                return
            if route.path == "/api/hardware":
                from .hardware import inventory
                self._json(200, {"hardware": inventory(path.parent)})
                return
            if route.path == "/api/voice":
                from .voice import available
                self._json(200, {"available": available(), "offline": True,
                                 "languages": "multilingual" if available() else None})
                return
            if route.path == "/api/tasks":
                self._json(200, {"tasks": list_tasks(path)})
                return
            match = re.fullmatch(r"/api/tasks/([a-f0-9-]{36})", route.path)
            if match:
                item = detail(path, match[1], include_draft=True)
                self._json(200, item) if item else self._json(404, {"error": "Unknown task."})
                return
            self._json(404, {"error": "Not found."})

        def do_POST(self):
            if not self._host_ok():
                return
            if not self._auth():
                return
            try:
                route = urlsplit(self.path)
                if route.query:
                    raise ValueError("Query strings are not supported.")
                if route.path == "/api/voice":
                    from .voice import transcribe
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 128 <= length <= 8 * 1024 * 1024:
                        raise ValueError("Voice recording must be 128 bytes–8 MiB.")
                    self._json(200, {"text": transcribe(self.rfile.read(length),
                                                       self.headers.get("Content-Type", ""))})
                    return
                data = self._body()
                if route.path == "/api/agents":
                    self._json(201, add_agent(path, data))
                    return
                if route.path == "/api/chat":
                    self._json(200, send_message(path, data.get("text"), data.get("agent", "opty")))
                    return
                if route.path == "/api/folders":
                    self._json(201, make_folder(Path.home(), data.get("path", "."), data.get("name")))
                    return
                match = re.fullmatch(r"/api/actions/([a-f0-9-]{36})/(approve|reject)", route.path)
                if match:
                    if data:
                        raise ValueError("Action decisions do not accept client-supplied fields.")
                    from .actions import decide

                    self._json(200, decide(path, match[1], match[2] == "approve"))
                    return
                if route.path == "/api/tasks":
                    task_id = submit(path, data.get("instruction"), provider_kind=data.get("provider_kind"),
                                     endpoint=data.get("endpoint", ""), model=data.get("model"),
                                     idempotency_key=data.get("idempotency_key"), api_key_env=data.get("api_key_env"))
                    self._json(201, {"task_id": task_id, "status": "queued"})
                    return
                match = re.fullmatch(r"/api/tasks/([a-f0-9-]{36})/(approve|cancel)", route.path)
                if match and match[2] == "approve":
                    self._json(200, approve(path, match[1], data.get("reviewer")))
                    return
                if match and match[2] == "cancel":
                    self._json(200, cancel(path, match[1]))
                    return
                self._json(404, {"error": "Not found."})
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._json(400, {"error": str(exc)})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve_desktop(path: Path, port: int = 8767) -> None:
    if not 1 <= port <= 65535:
        raise ValueError("Port must be 1–65535.")
    server = create_server(path, port, secrets.token_urlsafe(32), desktop_mode=True)
    print(f"OptyCore Desktop: http://127.0.0.1:{port}/", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()


def serve(path: Path, port: int = 8766, token_env: str = "OPTYCORE_OPERATOR_TOKEN") -> None:
    if not 1 <= port <= 65535:
        raise ValueError("Port must be 1–65535.")
    if not token_env.startswith("OPTYCORE_"):
        raise ValueError("Token variable name must start with OPTYCORE_.")
    token = os.environ.get(token_env, "")
    if len(token) < 32:
        raise ValueError(f"Set {token_env} to a random token of at least 32 characters.")
    server = create_server(path, port, token)
    print(f"OptyCore control: http://127.0.0.1:{port}/", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
