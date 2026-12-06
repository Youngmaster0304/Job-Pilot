import { createClient } from "@/lib/supabase/server";
import { SettingsPanel } from "@/components/settings-panel";

// Reads the session cookie at request time: dynamic route.
export const instant = false;

export default async function SettingsPage() {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  return (
    <SettingsPanel email={user?.email ?? ""} userId={user?.id ?? ""} />
  );
}
