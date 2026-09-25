import { createBrowserClient } from '@supabase/ssr';

// One client per tab. The anon key is meant to ship in clients; every rule that
// matters is a row-level security policy on the server (ADR 0004).
let client = null;
export function supabaseBrowser() {
  if (!client) {
    client = createBrowserClient(
      process.env.NEXT_PUBLIC_SUPABASE_URL,
      process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY,
    );
  }
  return client;
}
