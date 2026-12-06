import { Banner, Card } from "@/components/ui";

export default function ApplicationsPage() {
  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <p className="font-mono text-xs text-primary uppercase tracking-wide">
          applications
        </p>
        <h1 className="text-2xl font-semibold text-ink mt-1">
          Application tracker
        </h1>
      </div>
      <Banner tone="info">
        Phase B adds the status board: saved → tailored → applied → interview →
        offer / rejected, backed by the{" "}
        <span className="font-mono text-xs">applications</span> table with RLS
        already in place.
      </Banner>
      <Card className="text-sm text-muted-ink">
        Status transitions will be yours to move — the agent never marks a job
        as applied on your behalf.
      </Card>
    </div>
  );
}
