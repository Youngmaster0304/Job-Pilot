import { createClient } from "@/lib/supabase/server";
import { Banner, Card } from "@/components/ui";

// Reads the session cookie at request time: dynamic route.
export const instant = false;

export default async function ResumeStudioPage() {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <p className="font-mono text-xs text-primary uppercase tracking-wide">
          resume studio
        </p>
        <h1 className="text-2xl font-semibold text-ink mt-1">Resume studio</h1>
      </div>
      <Banner tone="info">
        Phase B builds this screen: your experience bank with stable bullet
        ids, per-job tailoring with side-by-side diff, per-bullet
        accept/reject/edit, ATS gap report, and ATS-safe DOCX/PDF export.
        Nothing reaches export without your acceptance.
      </Banner>
      <Card className="space-y-3 text-sm text-muted-ink">
        <p>
          The tailoring engine already exists on the backend
          (<span className="font-mono text-xs">POST /resume/analyze</span> and{" "}
          <span className="font-mono text-xs">POST /resume/tailor</span>) — it
          requires you to be signed in and validates every rewritten bullet
          against your source text.
        </p>
        <p className="font-mono text-xs">signed in as: {user?.email}</p>
      </Card>
    </div>
  );
}
