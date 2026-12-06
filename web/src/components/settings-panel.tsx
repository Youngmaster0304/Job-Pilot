"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, Mail, Save, Trash2, TriangleAlert } from "lucide-react";
import { createClient } from "@/lib/supabase/client";
import { api, ApiError, type MeResponse } from "@/lib/api";
import { Banner, Button, Card, Field, inputClass } from "@/components/ui";

type Alerts = MeResponse["alerts"];

const CHANNEL_HINTS: Record<string, string> = {
  email: "Digest emails. Weekly default; one-click unsubscribe on every send.",
  telegram: "Telegram digest via bot linking. Delivery lands in Phase C.",
  push: "Browser push (VAPID). Delivery lands in Phase C.",
};

export function SettingsPanel({
  email,
  userId,
}: {
  email: string;
  userId: string;
}) {
  const router = useRouter();
  const [alerts, setAlerts] = useState<Alerts | null>(null);
  const [channels, setChannels] = useState<MeResponse["notifications"]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<
    { tone: "info" | "danger"; text: string } | null
  >(null);
  const [deleteConfirm, setDeleteConfirm] = useState("");
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const supabase = createClient();
        const {
          data: { session },
        } = await supabase.auth.getSession();
        if (!session) return;
        const me = await api.me(session.access_token);
        if (!cancelled) {
          setAlerts(me.alerts);
          setChannels(me.notifications);
        }
      } catch (err) {
        if (!cancelled) {
          setNotice({
            tone: "danger",
            text: err instanceof ApiError ? err.message : "Could not load settings.",
          });
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  async function withToken(fn: (token: string) => Promise<unknown>) {
    const supabase = createClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session) throw new ApiError(401, "session expired, sign in again");
    return fn(session.access_token);
  }

  async function saveAlerts() {
    if (!alerts) return;
    setSaving(true);
    setNotice(null);
    try {
      await withToken((t) =>
        api.patchAlerts(t, {
          enabled: alerts.enabled,
          frequency: alerts.frequency,
          min_score: alerts.min_score,
        }),
      );
      setNotice({ tone: "info", text: "Alert settings saved." });
    } catch (err) {
      setNotice({
        tone: "danger",
        text: err instanceof Error ? err.message : "Save failed.",
      });
    } finally {
      setSaving(false);
    }
  }

  async function toggleChannel(channel: string, enabled: boolean) {
    setNotice(null);
    try {
      await withToken((t) => api.patchNotification(t, { channel, enabled }));
      setChannels((prev) => {
        const found = prev.some((c) => c.channel === channel);
        if (found) {
          return prev.map((c) =>
            c.channel === channel ? { ...c, enabled } : c,
          );
        }
        return [...prev, { channel, enabled, frequency: "weekly" }];
      });
    } catch (err) {
      setNotice({
        tone: "danger",
        text: err instanceof Error ? err.message : "Update failed.",
      });
    }
  }

  async function deleteAccount() {
    if (deleteConfirm !== "DELETE") return;
    setDeleting(true);
    setNotice(null);
    try {
      await withToken((t) => api.deleteMe(t));
      const supabase = createClient();
      await supabase.auth.signOut();
      router.push("/");
      router.refresh();
    } catch (err) {
      setNotice({
        tone: "danger",
        text: err instanceof Error ? err.message : "Deletion failed.",
      });
      setDeleting(false);
    }
  }

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-sm text-muted-ink">
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
        Loading settings…
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <p className="font-mono text-xs text-primary uppercase tracking-wide">
          settings
        </p>
        <h1 className="text-2xl font-semibold text-ink mt-1">Settings</h1>
        <p className="text-sm text-muted-ink mt-1 font-mono">{email}</p>
      </div>

      {notice ? <Banner tone={notice.tone}>{notice.text}</Banner> : null}

      {/* Alerts */}
      <Card className="space-y-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="font-semibold text-ink">Job alerts</h2>
            <p className="text-sm text-muted-ink mt-1">
              Match digests for new jobs above your threshold. Off by default —
              you opt in.
            </p>
          </div>
          <button
            role="switch"
            aria-checked={alerts?.enabled ?? false}
            aria-label="Enable job alerts"
            onClick={() =>
              setAlerts((a) => (a ? { ...a, enabled: !a.enabled } : a))
            }
            className={`relative h-6 w-11 shrink-0 rounded-full border transition-colors duration-150 ${
              alerts?.enabled
                ? "bg-accent border-accent"
                : "bg-muted border-line"
            }`}
          >
            <span
              className={`absolute top-0.5 h-4.5 w-4.5 rounded-full bg-white border border-line transition-all duration-150 ${
                alerts?.enabled ? "left-6" : "left-0.5"
              }`}
              style={{ height: "18px", width: "18px" }}
              aria-hidden
            />
          </button>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Frequency" hint="Weekly is the default.">
            <select
              value={alerts?.frequency ?? "weekly"}
              disabled={!alerts?.enabled}
              onChange={(e) =>
                setAlerts((a) =>
                  a
                    ? {
                        ...a,
                        frequency: e.target.value as Alerts["frequency"],
                      }
                    : a,
                )
              }
              className={inputClass}
            >
              <option value="weekly">Weekly digest</option>
              <option value="daily">Daily digest</option>
            </select>
          </Field>
          <Field
            label="Minimum match score"
            hint="Only sends when matches exceed this score."
          >
            <select
              value={alerts?.min_score ?? 0.6}
              disabled={!alerts?.enabled}
              onChange={(e) =>
                setAlerts((a) =>
                  a ? { ...a, min_score: Number(e.target.value) } : a,
                )
              }
              className={inputClass}
            >
              {[0.4, 0.5, 0.6, 0.7, 0.8].map((v) => (
                <option key={v} value={v}>
                  {v.toFixed(2)}
                </option>
              ))}
            </select>
          </Field>
        </div>

        <Button onClick={saveAlerts} disabled={saving || !alerts}>
          {saving ? (
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
          ) : (
            <Save className="h-4 w-4" aria-hidden />
          )}
          Save alert settings
        </Button>
      </Card>

      {/* Channels */}
      <Card className="space-y-4">
        <div>
          <h2 className="font-semibold text-ink">Delivery channels</h2>
          <p className="text-sm text-muted-ink mt-1">
            Choose where digests arrive. Email is the fallback channel.
          </p>
        </div>
        <ul className="divide-y divide-line">
          {(["email", "telegram", "push"] as const).map((channel) => {
            const pref = channels.find((c) => c.channel === channel);
            const enabled = pref?.enabled ?? false;
            return (
              <li
                key={channel}
                className="flex items-center justify-between gap-4 py-3"
              >
                <div className="flex items-center gap-3">
                  <Mail className="h-4 w-4 text-primary" aria-hidden />
                  <div>
                    <p className="text-sm font-medium text-ink capitalize">
                      {channel}
                    </p>
                    <p className="text-xs text-muted-ink">
                      {CHANNEL_HINTS[channel]}
                    </p>
                  </div>
                </div>
                <button
                  role="switch"
                  aria-checked={enabled}
                  aria-label={`Enable ${channel} channel`}
                  onClick={() => toggleChannel(channel, !enabled)}
                  className={`relative h-6 w-11 shrink-0 rounded-full border transition-colors duration-150 ${
                    enabled ? "bg-accent border-accent" : "bg-muted border-line"
                  }`}
                >
                  <span
                    className={`absolute top-0.5 rounded-full bg-white border border-line transition-all duration-150 ${
                      enabled ? "left-6" : "left-0.5"
                    }`}
                    style={{ height: "18px", width: "18px" }}
                    aria-hidden
                  />
                </button>
              </li>
            );
          })}
        </ul>
      </Card>

      {/* Danger zone */}
      <Card className="space-y-4 border-danger">
        <div className="flex items-start gap-3">
          <TriangleAlert
            className="h-5 w-5 text-danger shrink-0 mt-0.5"
            aria-hidden
          />
          <div>
            <h2 className="font-semibold text-danger">Delete account</h2>
            <p className="text-sm text-muted-ink mt-1">
              Permanently removes your profile, saved jobs, feedback, chat
              threads, resume versions, applications, alert settings and
              notification preferences. This cannot be undone.
            </p>
          </div>
        </div>
        <div className="flex flex-col sm:flex-row gap-3">
          <input
            value={deleteConfirm}
            onChange={(e) => setDeleteConfirm(e.target.value)}
            placeholder='Type "DELETE" to confirm'
            aria-label='Type DELETE to confirm'
            className={`${inputClass} sm:max-w-xs`}
          />
          <Button
            variant="danger"
            onClick={deleteAccount}
            disabled={deleteConfirm !== "DELETE" || deleting}
          >
            {deleting ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
            ) : (
              <Trash2 className="h-4 w-4" aria-hidden />
            )}
            Delete my account
          </Button>
        </div>
        <p className="font-mono text-xs text-muted-ink">user id: {userId}</p>
      </Card>
    </div>
  );
}
