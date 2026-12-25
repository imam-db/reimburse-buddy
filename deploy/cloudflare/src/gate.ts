// The gate in front of the container (ADR 0018). Every request that reaches the container starts it and keeps 4 GiB
// billed for `sleepAfter`, so requests that cannot come from a person using the app are answered here.
// Not a login: the app still checks the signed session cookie itself. No Cloudflare imports, so `node --test` runs it.

const SESSION_COOKIE = "rb_auth"; // the app's session cookie (web/reimburse_web/auth.py)
const OPEN_COOKIE = "rb_open"; // set by the button on the opening page
const OPEN_SECONDS = 12 * 60 * 60; // as long as the app's own session
const OPEN_PATH = "/_open"; // the button posts here; the container has no such route

/** Paths a person may have bookmarked: they get the opening page, anything else unknown gets 404. */
const APP_PATHS = /^\/(?:$|(?:login|logout|employee|manager|admin)(?:\/|$))/;

const HEADERS = {
  "Cache-Control": "no-store",
  "Content-Security-Policy":
    "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
  "Referrer-Policy": "same-origin",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
};

function hasCookie(request: Request, name: string): boolean {
  return (request.headers.get("cookie") ?? "").split(";").some((part) => {
    const [key, ...value] = part.trim().split("=");
    return key === name && value.join("=") !== "";
  });
}

/** Same rule as `safe_next` in auth.py: a local path only, so `next` can never lead to another site. */
export function safeNext(value: string | null): string {
  const next = (value ?? "").trim();
  if (!next.startsWith("/") || next.startsWith("//") || /[\\\u0000-\u001f]/.test(next)) return "/";
  if (next.startsWith("/login") || next.startsWith("/logout")) return "/";
  return next;
}

function escapeHtml(text: string): string {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function openingPage(next: string): string {
  return `<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Reimburse Buddy</title>
<style>
body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#f6f7f9;color:#1d2433;font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:30rem;margin:1.5rem;padding:2rem;background:#fff;border:1px solid #d5d9e0;border-radius:12px}
h1{margin:0 0 .75rem;font-size:1.35rem}
p{margin:.5rem 0}
button{margin:1rem 0 .5rem;padding:.7rem 1.5rem;border:0;border-radius:8px;background:#1a5fb4;color:#fff;font:inherit;font-weight:600;cursor:pointer}
button:hover{background:#164f96}
button:focus-visible{outline:3px solid #1d2433;outline-offset:2px}
.hint{color:#4a5568;font-size:.95rem}
</style>
</head>
<body>
<main>
<h1>Reimburse Buddy</h1>
<p>Aplikasi pengajuan dan pemeriksaan reimbursement karyawan.</p>
<form method="post" action="${OPEN_PATH}">
<input type="hidden" name="next" value="${escapeHtml(next)}">
<button type="submit">Masuk</button>
</form>
<p class="hint">Aplikasi dinyalakan saat dibutuhkan, jadi halaman masuk bisa muncul setelah beberapa saat.</p>
</main>
</body>
</html>`;
}

function text(body: string, status: number): Response {
  return new Response(body, { status, headers: { ...HEADERS, "Content-Type": "text/plain; charset=utf-8" } });
}

/** The answer to give without the container, or null when the request must be forwarded to it. */
export async function gate(request: Request): Promise<Response | null> {
  const url = new URL(request.url);
  if (url.protocol === "http:") {
    url.protocol = "https:";
    return new Response(null, { status: 301, headers: { Location: url.toString() } });
  }

  if (url.pathname === OPEN_PATH) {
    if (request.method !== "POST") return new Response(null, { status: 303, headers: { ...HEADERS, Location: "/" } });
    const next = safeNext(new URLSearchParams(await request.text()).get("next"));
    return new Response(null, {
      status: 303,
      headers: {
        ...HEADERS,
        Location: next === "/" ? "/login" : `/login?next=${encodeURIComponent(next)}`,
        "Set-Cookie": `${OPEN_COOKIE}=1; Path=/; Max-Age=${OPEN_SECONDS}; HttpOnly; Secure; SameSite=Lax`,
      },
    });
  }

  if (hasCookie(request, SESSION_COOKIE) || hasCookie(request, OPEN_COOKIE)) return null;

  const read = request.method === "GET" || request.method === "HEAD";
  if (url.pathname === "/robots.txt" && read) return text("User-agent: *\nDisallow: /\n", 200);
  // Deliberately not "ok", the app's own answer: this says only that the Worker is up. The deploy check sends the
  // open cookie to reach the real one.
  if (url.pathname === "/healthz" && read) return text("worker up, app not checked\n", 200);
  if (!APP_PATHS.test(url.pathname)) return text("Not found", 404);
  if (!read) return text("Silakan buka halaman utama dulu. / Please open the home page first.", 401);

  const wanted = /^\/login\/?$/.test(url.pathname) ? url.searchParams.get("next") : url.pathname + url.search;
  return new Response(openingPage(safeNext(wanted)), {
    status: 200,
    headers: { ...HEADERS, "Content-Type": "text/html; charset=utf-8" },
  });
}
