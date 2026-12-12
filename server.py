#!/usr/bin/env python3
"""Mo Tech Academy code runner: C# (.NET 8) + GDScript (Godot 4), headless, no external service."""
import glob, json, os, re, shutil, subprocess, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = (os.environ.get("RUNNER_TOKEN", "") or "").strip()
DOTNET = os.environ.get("DOTNET_BIN", "/usr/share/dotnet/dotnet")
GODOT = os.environ.get("GODOT_BIN", "/opt/godot/godot")
GD_TEMPLATE = os.environ.get("GD_TEMPLATE", "/opt/gd-template")
COMPILE_TIMEOUT = float(os.environ.get("COMPILE_TIMEOUT", "20"))
RUN_TIMEOUT = float(os.environ.get("RUN_TIMEOUT", "8"))
MAX_OUTPUT = 20000
MAX_CONCURRENCY = int(os.environ.get("MAX_CONCURRENCY", "2"))

def _find(pattern, default=""):
    hits = sorted(glob.glob(pattern))
    return hits[-1] if hits else default

DOTNET_ROOT = os.path.dirname(os.path.realpath(DOTNET))
CSC = _find(DOTNET_ROOT + "/sdk/*/Roslyn/bincore/csc.dll")
REFDIR = _find(DOTNET_ROOT + "/packs/Microsoft.NETCore.App.Ref/*/ref/net8.0")
REFS = ["-r:" + p for p in sorted(glob.glob(os.path.join(REFDIR, "*.dll")))] if REFDIR else []
GLOBAL_USINGS = """global using System;
global using System.Collections.Generic;
global using System.IO;
global using System.Linq;
global using System.Net.Http;
global using System.Threading;
global using System.Threading.Tasks;
"""
RUNTIMECONFIG = json.dumps({"runtimeOptions": {"tfm": "net8.0",
                          "framework": {"name": "Microsoft.NETCore.App", "version": "8.0.0"}}})

ENV = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1",
           DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1", DOTNET_gcServer="0",
           HOME="/tmp/home", XDG_CACHE_HOME="/tmp/home/.cache")
SLOTS = threading.BoundedSemaphore(MAX_CONCURRENCY)
BANNER = re.compile(r"^Godot Engine v[^\n]*\n(?:\n)?")

def _run(cmd, cwd, stdin_data, timeout, env=None):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, input=stdin_data or "", capture_output=True, text=True,
                           timeout=timeout, env=env or ENV)
        return p.returncode, p.stdout[-MAX_OUTPUT:], p.stderr[-MAX_OUTPUT:], time.time() - t0, False
    except subprocess.TimeoutExpired as e:
        out, err = e.stdout or b"", e.stderr or b""
        if isinstance(out, bytes): out = out.decode("utf-8", "replace")
        if isinstance(err, bytes): err = err.decode("utf-8", "replace")
        return -9, out[-MAX_OUTPUT:], err[-MAX_OUTPUT:] + "\n[timeout: stopped after %ss]" % timeout, time.time() - t0, True

def run_csharp(code, stdin_data):
    t_all = time.time()
    d = tempfile.mkdtemp(prefix="cs-", dir="/tmp/runs")
    try:
        with open(os.path.join(d, "Program.cs"), "w", encoding="utf-8") as f:
            f.write(code)
        with open(os.path.join(d, "prog.runtimeconfig.json"), "w") as f:
            f.write(RUNTIMECONFIG)
        with open(os.path.join(d, "GlobalUsings.cs"), "w") as f:
            f.write(GLOBAL_USINGS)
        cmd = [DOTNET, CSC, "-nologo", "-target:exe", "-langversion:12", "-nullable:enable",
               "-out:prog.dll"] + REFS + ["GlobalUsings.cs", "Program.cs"]
        rc, out, err, tc, _ = _run(cmd, d, None, COMPILE_TIMEOUT)
        if rc != 0:
            diag = re.sub(r"\n{3,}", "\n\n", (out or "") + (err or ""))
            return {"ok": False, "stage": "compile", "stdout": "", "stderr": diag[-8000:], "exitCode": rc,
                    "compileMs": int(tc * 1000), "ms": int((time.time() - t_all) * 1000)}
        rc, out, err, tr, to = _run([DOTNET, "prog.dll"], d, stdin_data, RUN_TIMEOUT)
        return {"ok": rc == 0, "stage": "run", "stdout": out, "stderr": err, "exitCode": rc,
                "compileMs": int(tc * 1000), "runMs": int(tr * 1000), "ms": int((time.time() - t_all) * 1000),
                "timedOut": to}
    finally:
        shutil.rmtree(d, ignore_errors=True)

def run_gdscript(code, stdin_data):
    t_all = time.time()
    d = tempfile.mkdtemp(prefix="gd-", dir="/tmp/runs")
    try:
        proj = os.path.join(d, "proj")
        shutil.copytree(GD_TEMPLATE, proj, symlinks=True)
        with open(os.path.join(proj, "user.gd"), "w", encoding="utf-8") as f:
            f.write(code)
        head = code.splitlines()[0] if code.strip() else ""
        tree_mode = ("SceneTree" in head) or ("MainLoop" in head)
        rc, out, err, tc, _ = _run([GODOT, "--headless", "--path", proj, "--check-only",
                                    "--script", "res://user.gd"], proj, None, COMPILE_TIMEOUT)
        if rc != 0:
            diag = BANNER.sub("", (err or "") + (out or ""))
            return {"ok": False, "stage": "compile", "stdout": "", "stderr": diag[-8000:], "exitCode": rc,
                    "compileMs": int(tc * 1000), "ms": int((time.time() - t_all) * 1000)}
        wait = 2.0 if any(k in code for k in ("await", "_process", "create_timer", "tween")) else 0.05
        env = dict(ENV, GD_MAX_WAIT=str(wait))
        cmd = [GODOT, "--headless", "--path", proj] + (["--script", "res://user.gd"] if tree_mode else [])
        rc, out, err, tr, to = _run(cmd, proj, stdin_data, RUN_TIMEOUT, env)
        return {"ok": rc == 0, "stage": "run", "stdout": BANNER.sub("", out or ""), "stderr": err, "exitCode": rc,
                "compileMs": int(tc * 1000), "runMs": int(tr * 1000), "ms": int((time.time() - t_all) * 1000),
                "timedOut": to}
    finally:
        shutil.rmtree(d, ignore_errors=True)

LANGS = {"csharp": run_csharp, "cs": run_csharp, "c#": run_csharp,
         "gdscript": run_gdscript, "gd": run_gdscript, "godot": run_gdscript}

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, fmt, *a):
        print("%s %s" % (self.address_string(), fmt % a), flush=True)
    def _json(self, status, obj):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.path == "/health":
            return self._json(200, {"ok": True, "dotnet": _version([DOTNET, "--version"]),
                                    "godot": _version([GODOT, "--version"]),
                                    "languages": ["csharp", "gdscript"]})
        self._json(404, {"ok": False, "error": "not found"})
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n > 0 else b""
        if self.path != "/run":
            return self._json(404, {"ok": False, "error": "not found"})
        if TOKEN and self.headers.get("X-Runner-Token") != TOKEN:
            return self._json(401, {"ok": False, "error": "unauthorized"})
        try:
            body = json.loads(raw or b"{}")
        except Exception:
            return self._json(400, {"ok": False, "error": "bad json"})
        lang, code = str(body.get("language", "")).lower(), body.get("code", "")
        stdin_data = body.get("stdin", "")
        if not isinstance(code, str) or not code.strip() or len(code) > 100000:
            return self._json(400, {"ok": False, "error": "bad code"})
        fn = LANGS.get(lang)
        if not fn:
            return self._json(400, {"ok": False, "error": "unsupported language: " + lang})
        with SLOTS:
            res = fn(code, stdin_data)
        res["language"] = lang
        self._json(200, res)

def _version(cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=20, env=ENV)
        return p.stdout.strip() or ("ERR:" + (p.stderr or "").strip()[:300])
    except Exception as e:
        return "ERR:" + str(e)[:300]

if __name__ == "__main__":
    os.makedirs("/tmp/runs", exist_ok=True)
    os.makedirs("/tmp/home", exist_ok=True)
    print("csc:", CSC, "refs:", len(REFS), "godot:", GODOT, flush=True)
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8080"))), Handler).serve_forever()
