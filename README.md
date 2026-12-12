# Mo Tech Academy — code runner (C# .NET 8 + GDScript / Godot 4)

A tiny self-hosted code runner for the academy editor. One container, two extra languages:

| Language | Engine | What runs |
|---|---|---|
| `csharp` | .NET 8 SDK (`csc` direct, no MSBuild) | C# 12: top-level statements, records, LINQ, `async`/`await`, `Console` I/O |
| `gdscript` | Godot 4.7.2 (`--headless`) | GDScript: `extends Node` + `_ready()`, `extends Node2D`, `extends RefCounted` + `_init()`, `extends SceneTree` + `_init()` |

No external service, no API key, no per-run cost. Everything runs inside the container.

## API

`GET /health` → `{"ok":true,"dotnet":"8.0.x","godot":"4.7.2...","languages":["csharp","gdscript"]}`

`POST /run` (header `X-Runner-Token: <RUNNER_TOKEN>` when the token env var is set)

```json
{"language": "csharp", "code": "Console.WriteLine(\"hi\");", "stdin": "optional"}
```

Response:

```json
{"ok": true, "stage": "run", "stdout": "hi\n", "stderr": "", "exitCode": 0,
 "compileMs": 460, "runMs": 30, "ms": 500, "timedOut": false, "language": "csharp"}
```

- `stage: "compile"` + `stderr` holding the compiler message when the code does not build.
- `timedOut: true` when the program was killed at `RUN_TIMEOUT` (default 8 s).
- GDScript syntax errors come back from a `--check-only` pass in ~0.2 s, so a typo never
  makes the learner wait for the timeout.

## Run locally

```bash
docker build -t motech-runner .
docker run -p 8080:8080 -e RUNNER_TOKEN=secret motech-runner
curl -s localhost:8080/health
curl -s -X POST localhost:8080/run -H 'X-Runner-Token: secret' -H 'Content-Type: application/json' \
  -d '{"language":"csharp","code":"record P(int A);\nConsole.WriteLine(new P(42).A);"}'
```

## Deploy free on Render (no credit card)

Render's free web service builds this Dockerfile straight from a Git repo:

1. Push this folder to a GitHub repo (e.g. `motechacademyeg/code-runner`).
2. Render dashboard → **New → Web Service** → connect that repo.
   Language is detected as **Docker**; Instance type **Free**; region **Frankfurt** (closest to Egypt).
3. Environment variable: `RUNNER_TOKEN=<long random string>`.
4. Create. First build takes ~5–8 minutes (downloads the .NET SDK and Godot).
5. Health check path: `/health`.

Free-tier facts (render.com/hosting/docker, checked 2026-12-12): **no credit card required**,
750 instance hours per month (one service can run all month), 512 MB RAM, spins down after
15 idle minutes and wakes in about a minute, and Render may restart free services at any time.

Because of the 15-minute spin-down, add a keep-alive cron in the existing Cloudflare Worker
(`worker-proxy.js` in this folder) so the first learner request never waits for a cold start.

## Environment variables

| Name | Default | Meaning |
|---|---|---|
| `RUNNER_TOKEN` | *(empty = no auth)* | required value of the `X-Runner-Token` header |
| `PORT` | `10000` | listen port (Render sets it) |
| `RUN_TIMEOUT` | `8` | seconds a program may run before it is killed |
| `COMPILE_TIMEOUT` | `20` | seconds allowed for compile / parse check |
| `MAX_CONCURRENCY` | `2` | simultaneous runs (keeps memory under 512 MB) |
| `GODOT_VERSION` | `4.7.2` | Godot build arg |

## Measured on 1 vCPU (this repo's test box)

| Case | Time | Peak RAM |
|---|---|---|
| C# top-level statements + record + LINQ | 0.52 s | 109 MB |
| C# `async` + `Console.ReadLine()` | 0.53 s | 109 MB |
| C# compile error | 0.38 s | 109 MB |
| GDScript `extends Node` + `_ready()` | 0.41 s | 102 MB |
| GDScript `extends Node2D` | 0.39 s | 102 MB |
| GDScript `extends SceneTree` + `_init()` | 0.30 s | 102 MB |
| GDScript syntax error (parse check only) | 0.16 s | 102 MB |
| GDScript with `await create_timer(1.0)` | 2.3 s | 102 MB |
| Infinite loop | killed at 8 s | — |

These numbers are from a 1 vCPU / 2 GB box, i.e. pessimistic versus the 2 vCPU
of a normal VM. Everything is well inside the 10 s budget.

C# is compiled with `csc` directly (no MSBuild): ~0.45 s and ~109 MB instead of
~0.8 s and ~176 MB. `global using` lines are added so the code behaves like the
`dotnet new console` .NET 8 template (implicit usings, `nullable enable`, C# 12).
