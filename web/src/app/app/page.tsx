import { Sparkles, Radar, FileText, Bell } from "lucide-react";
import { createClient } from "@/lib/supabase/server";
import { Card } from "@/components/ui";
import { SearchDemo } from "@/components/search-demo";

// Reads the session cookie at request time: dynamic route.
export const instant = false;

const roadmap = [
  {
    icon: Radar,
    title: "Agent matching",
    body: "The agent learns your target roles and searches every board on your behalf. Landing in Phase 3.",
  },
  {
    icon: FileText,
    title: "Tailored resume + ATS score",
    body: "Per-job rewrites traceable to your real bullets, with a gap report. Built on the existing tailoring engine.",
  },
  {
    icon: Bell,
    title: "Weekly match alerts",
    body: "Opt-in digests of new matches above your threshold. One-click unsubscribe, no spam.",
  },
];

export default async function DashboardPage() {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  const name =
    (user?.user_metadata?.full_name as string | undefined) ??
    user?.email?.split("@")[0] ??
    "there";

  return (
    <div className="space-y-8">
      <div>
        <p className="font-mono text-xs text-primary uppercase tracking-wide">
          dashboard
        </p>
        <h1 className="text-2xl font-semibold text-ink mt-1">
          Welcome back, {name}
        </h1>
        <p className="text-muted-ink mt-1 text-sm">
          Search live postings now — personalization arrives as you add your
          resume.
        </p>
      </div>

      <section aria-labelledby="search-heading" className="space-y-3">
        <h2 id="search-heading" className="text-sm font-semibold text-ink">
          Search 14,000+ open roles
        </h2>
        <Card>
          <SearchDemo initialQuery="entry level python" />
        </Card>
      </section>

      <section aria-labelledby="roadmap-heading" className="space-y-3">
        <h2 id="roadmap-heading" className="text-sm font-semibold text-ink">
          What the agent will do for you
        </h2>
        <div className="grid gap-4 sm:grid-cols-3">
          {roadmap.map((item) => (
            <Card key={item.title} className="space-y-2">
              <item.icon className="h-5 w-5 text-primary" aria-hidden />
              <h3 className="font-medium text-ink text-sm">{item.title}</h3>
              <p className="text-xs text-muted-ink leading-relaxed">
                {item.body}
              </p>
            </Card>
          ))}
        </div>
      </section>

      <section className="flex items-center gap-3 rounded-lg border border-accent bg-green-50 px-4 py-3 text-sm text-primary-deep">
        <Sparkles className="h-4 w-4 text-accent shrink-0" aria-hidden />
        Every resume claim must be accepted by you before export — the agent
        never invents experience.
      </section>
    </div>
  );
}
