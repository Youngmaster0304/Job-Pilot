"use client";

import { createBrowserClient } from "@supabase/ssr";

/** Browser-side Supabase client (anon key only; never a service key). */
export function createClient() {
  return createBrowserClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
  );
}
