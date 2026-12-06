/**
 * E2E login test against the local stack — no test framework, plain script.
 *
 * Flow: signInWithOtp (PKCE, verifier stored in cookie jar)
 *    -> magic-link email lands in Mailpit
 *    -> follow GoTrue verify URL (manual redirect)
 *    -> hit the REAL /auth/callback route with the verifier cookie
 *    -> follow session cookies to /app and assert the dashboard renders.
 *
 * Run: node scripts/e2e-login.mjs   (web/ dev or prod server on :3001)
 */
import { createServerClient } from "@supabase/ssr";

const APP = "http://localhost:3001";
const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL ?? "http://localhost:54321";
const ANON = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ?? "local-dev-anon-key";
const MAILPIT = "http://localhost:54324";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const fail = (msg) => {
  console.error("FAIL:", msg);
  process.exit(1);
};

// --- cookie jar shared with the Next.js requests ---
const jar = new Map();
const cookieHeader = () =>
  [...jar.entries()].map(([n, c]) => `${n}=${c.value}`).join("; ");
const collect = {
  getAll: () => [...jar.entries()].map(([name, c]) => ({ name, value: c.value })),
  setAll: (list) =>
    list.forEach(({ name, value, options }) => jar.set(name, { value, options })),
};

const supabase = createServerClient(SUPABASE_URL, ANON, { cookies: collect });

const email = `e2e-${Date.now()}-${Math.floor(Math.random() * 1e6)}@jobpilot.test`;
console.log("1) requesting magic link for", email);
const { error } = await supabase.auth.signInWithOtp({
  email,
  options: { emailRedirectTo: `${APP}/auth/callback?next=%2Fapp` },
});
if (error) fail(`signInWithOtp: ${error.message}`);
if (![...jar.keys()].some((k) => k.includes("code-verifier")))
  fail("no PKCE code-verifier cookie was stored");
console.log("   cookies:", [...jar.keys()].join(", "));

// --- wait for the email in Mailpit ---
console.log("2) polling Mailpit for the message...");
let messageId = null;
for (let i = 0; i < 30 && !messageId; i++) {
  await sleep(1000);
  const list = await fetch(`${MAILPIT}/api/v1/messages?limit=20`).then((r) =>
    r.json(),
  );
  const hit = list.messages.find(
    (m) => (m.To ?? []).some((t) => t.Address === email),
  );
  if (hit) messageId = hit.ID;
}
if (!messageId) fail("magic-link email never arrived in Mailpit");
console.log("   email arrived, id:", messageId);

const msg = await fetch(`${MAILPIT}/api/v1/message/${messageId}`).then((r) =>
  r.json(),
);
const html = msg.HTML ?? msg.Text ?? "";
const match = html.match(/href="([^"]*(?:verify|confirm)[^"]*)"/i);
if (!match) fail("no verify/confirm link found in the email");
const verifyUrl = match[1]
  .replace(/&amp;/g, "&")
  .replace(/http:\/\/localhost:54321/g, "http://localhost:54321");
console.log("3) verify link found, following it...");

// --- GoTrue verify -> should bounce to our callback with ?code= ---
const verified = await fetch(verifyUrl, { redirect: "manual" });
const location = verified.headers.get("location");
if (verified.status !== 302 && verified.status !== 307 && !location)
  fail(`verify returned ${verified.status} without a redirect`);
if (!location || !location.includes("/auth/callback"))
  fail(`verify redirected to unexpected place: ${location}`);
console.log("   redirected to callback:", location.slice(0, 90) + "...");

// --- the REAL Next.js callback route does the code exchange ---
const cbUrl = location.startsWith("http") ? location : `${APP}${location}`;
const cb = await fetch(cbUrl, {
  redirect: "manual",
  headers: { cookie: cookieHeader() },
});
const cbSetCookies = cb.headers.getSetCookie?.() ?? [];
for (const c of cbSetCookies) {
  const [pair] = c.split(";");
  const idx = pair.indexOf("=");
  jar.set(pair.slice(0, idx).trim(), { value: pair.slice(idx + 1).trim() });
}
const cbLoc = cb.headers.get("location");
if (cb.status !== 307 && cb.status !== 302)
  fail(`callback returned ${cb.status} (expected redirect), body: ${(await cb.text()).slice(0, 200)}`);
if (!cbLoc || !cbLoc.endsWith("/app"))
  fail(`callback redirected to ${cbLoc}, expected .../app`);
const hasSession = [...jar.keys()].some(
  (k) => k.includes("auth-token") && !k.includes("code-verifier"),
);
if (!hasSession) fail("callback set no session cookie");
console.log("4) callback exchanged code -> session cookie set, -> /app");

// --- authenticated dashboard render ---
const page = await fetch(`${APP}/app`, {
  redirect: "manual",
  headers: { cookie: cookieHeader() },
});
if (page.status !== 200) fail(`/app returned ${page.status} for an authenticated session`);
const body = await page.text();
if (!body.includes("Welcome back")) fail("dashboard did not render the greeting");
if (!body.includes(email)) fail("dashboard did not show the signed-in identity");
console.log("5) /app rendered 200 with greeting + identity");

// --- sign-out sanity: session revoked, wall back up ---
await supabase.auth.signOut();
const after = await fetch(`${APP}/app`, {
  redirect: "manual",
  headers: { cookie: cookieHeader() },
});
if (after.status !== 307) fail(`/app after signOut returned ${after.status}, expected 307`);
console.log("6) after signOut /app -> 307 login wall again");

console.log("\nPASS: full magic-link login e2e (6 steps)");
