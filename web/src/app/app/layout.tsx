import Link from "next/link";
import type { ReactNode } from "react";
import { redirect } from "next/navigation";
import { LayoutDashboard, Settings, Sparkles, Briefcase } from "lucide-react";
import { createClient } from "@/lib/supabase/server";
import { Logo } from "@/components/ui";
import { SignOutButton } from "@/components/sign-out-button";

// Session check reads cookies() at request time: this segment is dynamic.
export const instant = false;

export default async function AppLayout({
  children,
}: {
  children: ReactNode;
}) {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) redirect("/login?next=/app");

  const nav = [
    { href: "/app", label: "Dashboard", icon: LayoutDashboard, exact: true },
    { href: "/app/resume", label: "Resume studio", icon: Sparkles },
    { href: "/app/applications", label: "Applications", icon: Briefcase },
    { href: "/app/settings", label: "Settings", icon: Settings },
  ];

  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-line bg-card">
        <div className="mx-auto max-w-6xl px-4 h-14 flex items-center justify-between">
          <div className="flex items-center gap-8">
            <Logo href="/app" />
            <nav aria-label="Primary" className="hidden sm:flex items-center gap-1">
              {nav.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm text-muted-ink hover:text-primary hover:bg-sky-50 transition-colors duration-150"
                >
                  <item.icon className="h-4 w-4" aria-hidden />
                  {item.label}
                </Link>
              ))}
            </nav>
          </div>
          <div className="flex items-center gap-4">
            <span className="hidden md:block font-mono text-xs text-muted-ink max-w-[180px] truncate">
              {user.email}
            </span>
            <SignOutButton />
          </div>
        </div>
        {/* Mobile nav */}
        <nav
          aria-label="Primary mobile"
          className="sm:hidden flex overflow-x-auto border-t border-line"
        >
          {nav.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="flex items-center gap-1.5 px-4 py-2.5 text-sm text-muted-ink whitespace-nowrap hover:text-primary transition-colors duration-150"
            >
              <item.icon className="h-4 w-4" aria-hidden />
              {item.label}
            </Link>
          ))}
        </nav>
      </header>
      <main className="flex-1 mx-auto w-full max-w-6xl px-4 py-8">
        {children}
      </main>
      <footer className="border-t border-line py-4">
        <p className="mx-auto max-w-6xl px-4 font-mono text-xs text-muted-ink">
          JobPilot · free tiers only · your data stays yours
        </p>
      </footer>
    </div>
  );
}
