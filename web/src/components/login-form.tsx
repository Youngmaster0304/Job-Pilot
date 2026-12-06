"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { Fingerprint, Mail, Loader2 } from "lucide-react";
import { createClient } from "@/lib/supabase/client";
import { Banner, Button, Field, inputClass } from "@/components/ui";

/**
 * Sign-in: Google OAuth (scopes openid/email/profile ONLY — Gmail scopes are
 * never requested) + magic link. Both return through /auth/callback.
 */
export function LoginForm() {
  const searchParams = useSearchParams();
  const next = searchParams.get("next") ?? "/app";
  const [email, setEmail] = useState("");
  const [status, setStatus] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState<string | null>(
    searchParams.get("error") === "auth" ? "Sign-in failed, please try again." : null,
  );

  const callback = () =>
    `${window.location.origin}/auth/callback?next=${encodeURIComponent(next)}`;

  async function sendMagicLink(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setStatus("sending");
    const supabase = createClient();
    const { error: err } = await supabase.auth.signInWithOtp({
      email: email.trim(),
      options: { emailRedirectTo: callback() },
    });
    if (err) {
      setError(err.message);
      setStatus("idle");
    } else {
      setStatus("sent");
    }
  }

  async function signInWithGoogle() {
    setError(null);
    const supabase = createClient();
    // Scopes are explicit: openid/email/profile only. Gmail or drive scopes
    // are never requested (they would widen what the app can read).
    const { error: err } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: callback(), scopes: "openid email profile" },
    });
    if (err) setError(err.message);
  }

  return (
    <div className="space-y-5">
      {error ? <Banner tone="danger">{error}</Banner> : null}
      {status === "sent" ? (
        <Banner tone="info">
          Check your inbox — we sent a magic link to{" "}
          <span className="font-mono">{email}</span>. Click it to sign in.
        </Banner>
      ) : null}

      <Button
        variant="ghost"
        className="w-full py-3"
        onClick={signInWithGoogle}
        type="button"
      >
        <GoogleMark />
        Continue with Google
      </Button>

      <div className="flex items-center gap-3 text-xs text-muted-ink">
        <span className="h-px flex-1 bg-line" aria-hidden />
        or use a magic link
        <span className="h-px flex-1 bg-line" aria-hidden />
      </div>

      <form onSubmit={sendMagicLink} className="space-y-4">
        <Field label="Email" hint="No password — we send a one-time sign-in link.">
          <input
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className={inputClass}
          />
        </Field>
        <Button
          type="submit"
          variant="primary"
          className="w-full py-3"
          disabled={status === "sending"}
        >
          {status === "sending" ? (
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
          ) : (
            <Mail className="h-4 w-4" aria-hidden />
          )}
          {status === "sending" ? "Sending…" : "Send magic link"}
        </Button>
      </form>

      <p className="flex items-center justify-center gap-1.5 text-xs text-muted-ink">
        <Fingerprint className="h-3.5 w-3.5" aria-hidden />
        Scopes: openid · email · profile — never mail access.
      </p>
    </div>
  );
}

function GoogleMark() {
  return (
    <svg viewBox="0 0 24 24" className="h-4 w-4" aria-hidden>
      <path
        fill="currentColor"
        d="M21.35 11.1H12v2.98h5.35c-.5 2.5-2.6 3.9-5.35 3.9a5.98 5.98 0 1 1 0-11.96c1.44 0 2.73.55 3.72 1.44l2.2-2.2A9.03 9.03 0 0 0 12 3a9 9 0 1 0 0 18c5.2 0 8.65-3.65 8.65-8.8 0-.6-.07-1.17-.2-1.72Z"
      />
    </svg>
  );
}
