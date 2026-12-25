// Run with: npm test (Node 22.18+ strips the types).
import { test } from "node:test";
import assert from "node:assert/strict";
import { gate, safeNext } from "../src/gate.ts";

const ORIGIN = "https://reimbursebuddy.my.id";
const ask = (path: string, init: RequestInit = {}) => gate(new Request(ORIGIN + path, init));
const withCookie = (cookie: string) => ({ headers: { cookie } });

test("a visitor without cookies gets the opening page, not the container", async () => {
  for (const path of ["/", "/login", "/admin", "/admin/claims/CLM-1", "/employee", "/manager"]) {
    const r = await ask(path);
    assert.equal(r?.status, 200, path);
    assert.match(await r!.text(), /action="\/_open"/);
  }
});

test("scanner paths and writes never reach the container", async () => {
  for (const path of ["/wp-login.php", "/.env", "/metrics", "/static/app.css", "/administrator", "/loginx"]) {
    assert.equal((await ask(path))?.status, 404, path);
  }
  assert.equal((await ask("/login", { method: "POST", body: "email=a" }))?.status, 401);
  assert.equal((await ask("/robots.txt"))?.status, 200);
});

test("the button sets the open cookie and leads to the login form", async () => {
  const r = await ask("/_open", { method: "POST", body: new URLSearchParams({ next: "/admin?batch=1" }) });
  assert.equal(r?.status, 303);
  assert.equal(r!.headers.get("location"), "/login?next=%2Fadmin%3Fbatch%3D1");
  assert.match(r!.headers.get("set-cookie") ?? "", /^rb_open=1; .*HttpOnly; Secure; SameSite=Lax$/);
  const plain = await ask("/_open", { method: "POST", body: "" });
  assert.equal(plain!.headers.get("location"), "/login");
  const followed = await ask("/_open");
  assert.equal(followed!.headers.get("location"), "/");
  assert.equal(followed!.headers.get("set-cookie"), null);
});

test("a session or the open cookie forwards every request, writes included", async () => {
  for (const cookie of ["rb_auth=abc", "rb_open=1", "x=1; rb_auth=a|b=c"]) {
    for (const path of ["/", "/login", "/healthz", "/static/app.css"]) {
      assert.equal(await ask(path, withCookie(cookie)), null, `${cookie} ${path}`);
    }
    assert.equal(await ask("/login", { method: "POST", body: "a=b", ...withCookie(cookie) }), null);
  }
  for (const cookie of ["rb_auth=", "xrb_auth=1", "rb_open"]) assert.notEqual(await ask("/", withCookie(cookie)), null);
});

test("/healthz without the cookie never looks like the app's own ok", async () => {
  const r = await ask("/healthz");
  assert.equal(r?.status, 200);
  assert.notEqual((await r!.text()).trim(), "ok");
});

test("http goes to https before anything else", async () => {
  const r = await gate(new Request("http://reimbursebuddy.my.id/login?next=%2Fadmin", withCookie("rb_open=1")));
  assert.equal(r?.status, 301);
  assert.equal(r!.headers.get("location"), `${ORIGIN}/login?next=%2Fadmin`);
});

test("next stays on this site and is escaped", async () => {
  for (const bad of ["//evil.example", "https://evil.example", "/\\evil", "/a\r\nb", "/login", "/logout", "", null]) {
    assert.equal(safeNext(bad), "/", String(bad));
  }
  assert.equal(safeNext("/admin?batch=2"), "/admin?batch=2");
  const html = await (await ask(`/login?next=${encodeURIComponent('/"><script>')}`))!.text();
  assert.ok(!html.includes("<script>"));
});
