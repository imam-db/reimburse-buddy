// Worker in front of the Reimburse Buddy container (ADR 0014; the demo container was removed by ADR 0015). No
// application logic: it checks the Host, answers visitors who have not opened the app yet (gate.ts, ADR 0018), starts
// the container if it sleeps, waits for port 8080 and forwards the request unchanged.
import { Container, getContainer } from "@cloudflare/containers";
import { gate } from "./gate";

const PORT = 8080;
const INSTANCE = "main"; // one fixed name per class: each instance is a singleton (max_instances: 1)

// Names of the variables the container receives, WITHOUT the prefix. They come from deploy/env.app.example.
// In the Worker they are stored as APP_<NAME> (wrangler "vars" for plain values, `wrangler secret put` for the
// secrets); the prefix is stripped before they reach the container.
const APP_VARS = [
  // plain values (wrangler.jsonc "vars")
  "APP_ENV",
  "REIMBURSE_PLAN_BACKEND",
  "REIMBURSE_AGENT_MODEL",
  "REIMBURSE_AGENT_BASE_URL",
  "REIMBURSE_EXTRACTOR",
  "EMPLOYEE_QA",
  "REIMBURSE_TRUST_CF_CONNECTING_IP", // ADR 0016: safe only because the Worker is the only way in
  // optional agent limits (plain values; defaults apply when unset)
  "REIMBURSE_AGENT_MAX_TOKENS",
  "REIMBURSE_AGENT_RUN_DEADLINE",
  "REIMBURSE_AGENT_APPROVAL_DEADLINE",
  "REIMBURSE_INVESTIGATE_MAX_PER_MIN",
  "REIMBURSE_APPROVAL_DEADLINE_MIN",
  // secrets (wrangler secret put APP_<NAME>)
  "REIMBURSE_AUDIT_DATABASE_URL",
  "REIMBURSE_AUTH_DATABASE_URL", // optional
  "REIMBURSE_STATE_DATABASE_URL", // optional
  "REIMBURSE_DEMO_SESSION_KEY",
  "REIMBURSE_AGENT_API_KEY",
  "LLM_DAILY_BUDGET_USD",
  "LLM_PRICE_INPUT_MISS_PER_MTOK",
  "LLM_PRICE_INPUT_HIT_PER_MTOK",
  "LLM_PRICE_OUTPUT_PER_MTOK",
  "VISION_API_BASE", // optional, only for REIMBURSE_EXTRACTOR=vision
  "VISION_MODEL", // optional
  "VISION_API_KEY", // optional
] as const;


interface Env {
  APP_CONTAINER: DurableObjectNamespace<Container<object>>;
  // APP_* variables and secrets are read by name from this bag.
  [name: string]: unknown;
}

/** The values of `names` found in the Worker env as `<prefix>_<name>`, keyed by the unprefixed name. */
function pick(env: Env, prefix: "APP", names: readonly string[]): Record<string, string> {
  const out: Record<string, string> = {};
  for (const name of names) {
    const value = env[`${prefix}_${name}`];
    if (typeof value === "string" && value !== "") out[name] = value;
  }
  return out;
}

export class AppContainer extends Container<Env> {
  defaultPort = PORT;
  sleepAfter = "45m"; // longer than the 30-minute approval deadline, so a waiting approval keeps it alive

  constructor(ctx: ConstructorParameters<typeof Container<Env>>[0], env: Env) {
    super(ctx, env);
    this.envVars = pick(env, "APP", APP_VARS);
  }
}


/** Small "starting" page for browsers while a cold container is not ready yet. Inline CSS, refreshes by itself. */
const STARTING_PAGE = `<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="5">
<title>Aplikasi sedang disiapkan</title>
<style>
body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#f6f7f9;color:#1d2433;font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:30rem;margin:1.5rem;padding:2rem;background:#fff;border:1px solid #d5d9e0;border-radius:12px}
h1{margin:0 0 .75rem;font-size:1.35rem}
p{margin:.5rem 0}
.hint{color:#4a5568;font-size:.95rem}
</style>
</head>
<body>
<main role="status">
<h1>Aplikasi sedang disiapkan&hellip;</h1>
<p>Reimburse Buddy sedang dinyalakan setelah beberapa saat tidak dipakai. Proses ini bisa memakan waktu hingga satu menit.</p>
<p class="hint">Halaman ini memuat ulang sendiri setiap 5 detik. Anda tidak perlu melakukan apa pun.</p>
</main>
</body>
</html>`;

function wantsHtmlPage(request: Request): boolean {
  return (
    (request.method === "GET" || request.method === "HEAD") &&
    (request.headers.get("accept") ?? "").includes("text/html")
  );
}

function startingResponse(request: Request): Response {
  const headers = { "Retry-After": "5", "Cache-Control": "no-store" };
  if (wantsHtmlPage(request)) {
    return new Response(request.method === "HEAD" ? null : STARTING_PAGE, {
      status: 503,
      headers: { ...headers, "Content-Type": "text/html; charset=utf-8" },
    });
  }
  return new Response("The service is starting. Try again in a moment.", { status: 503, headers });
}

/** The request to forward: CF-Connecting-IP comes only from the inbound request (set by Cloudflare), never from a
 *  value a client could have supplied through another path (ADR 0016). */
function forwardedRequest(request: Request): Request {
  const headers = new Headers(request.headers);
  const ip = request.headers.get("cf-connecting-ip");
  if (ip) headers.set("CF-Connecting-IP", ip);
  else headers.delete("CF-Connecting-IP");
  return new Request(request, { headers });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const host = new URL(request.url).hostname.toLowerCase();
    let stub: DurableObjectStub<Container<object>>;
    if (host === "reimbursebuddy.my.id") {
      stub = getContainer(env.APP_CONTAINER, INSTANCE);
    } else {
      return new Response("Not found", { status: 404 });
    }
    const answer = await gate(request);
    if (answer) return answer;
    try {
      // Starts the container if it is asleep and returns once port 8080 accepts connections.
      await stub.startAndWaitForPorts(PORT, { portReadyTimeoutMS: 45_000 });
    } catch (error) {
      console.error("container did not start", error);
      return startingResponse(request);
    }
    return stub.fetch(forwardedRequest(request));
  },
} satisfies ExportedHandler<Env>;
