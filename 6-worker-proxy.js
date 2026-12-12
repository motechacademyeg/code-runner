// Drop-in additions for the existing Cloudflare Worker (motech-code-runner).
// Keeps the academy editor on one hostname: /run/csharp and /run/gdscript -> the runner.

const RUNNER_URL = "https://motech-code-runner.onrender.com"; // <- the Render URL
// Store the token as a Worker secret:  wrangler secret put RUNNER_TOKEN

async function runOnRunner(env, language, code, stdin) {
  const call = () => fetch(`${RUNNER_URL}/run`, {
    method: "POST",
    headers: { "content-type": "application/json", "x-runner-token": env.RUNNER_TOKEN },
    body: JSON.stringify({ language, code, stdin }),
  });
  let res = await call();
  // Free instance may have spun down: Render answers 502/503 while it boots (~60 s).
  if (res.status === 502 || res.status === 503) {
    await new Promise((r) => setTimeout(r, 15000));
    res = await call();
  }
  const data = await res.json().catch(() => ({ ok: false, stage: "run", stdout: "",
    stderr: "runner unavailable, try again in a minute", exitCode: -1 }));
  return new Response(JSON.stringify(data), { headers: { "content-type": "application/json" } });
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.pathname === "/run/csharp" || url.pathname === "/run/gdscript") {
      const body = await request.json();
      const language = url.pathname.endsWith("csharp") ? "csharp" : "gdscript";
      return runOnRunner(env, language, body.code, body.stdin ?? "");
    }
    return new Response("not found", { status: 404 });
  },

  // Keeps the free Render instance warm so no learner hits a ~60 s cold start.
  async scheduled(event, env, ctx) {
    ctx.waitUntil(fetch(`${RUNNER_URL}/health`).catch(() => {}));
  },
};

/* wrangler.toml
[triggers]
crons = ["*/10 * * * *"]
*/
