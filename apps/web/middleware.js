import { NextResponse } from 'next/server';
import { createServerClient } from '@supabase/ssr';

/**
 * SESSION REFRESH - NOT ACCESS CONTROL.
 *
 * This file refuses nothing. Server Components cannot write cookies, so a token
 * refresh that lands in one is thrown away; middleware is where it belongs.
 * Without it a long-lived tab eventually carries an access token the server no
 * longer accepts.
 *
 * It must FAIL OPEN. Supabase unreachable or env vars missing is not this
 * file's decision to make - the page authenticates itself and will show a
 * signed-out state if it needs to. Failing closed here would turn a transient
 * auth problem into a total outage of pages perfectly capable of answering.
 *
 * Access control is RLS: `anon` can read nothing, and every policy is written
 * against auth.uid(). There is no service-role key in this application.
 */
function exempt(pathname) {
  return pathname.startsWith('/_next/')
      || pathname.startsWith('/favicon')
      || pathname.startsWith('/brand/');
}

export async function middleware(request) {
  if (exempt(request.nextUrl.pathname)) return NextResponse.next();

  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  if (!url || !key) return NextResponse.next();

  // Reassigned inside setAll: @supabase/ssr writes refreshed cookies onto both
  // the request and the response, and a response built before that happened
  // would drop the refresh silently.
  let response = NextResponse.next({ request });
  try {
    const supabase = createServerClient(url, key, {
      cookies: {
        getAll: () => request.cookies.getAll(),
        setAll: (toSet) => {
          for (const { name, value } of toSet) request.cookies.set(name, value);
          response = NextResponse.next({ request });
          for (const { name, value, options } of toSet) response.cookies.set(name, value, options);
        },
      },
    });
    // getUser(), not getSession(): only getUser() contacts the auth server,
    // which is what triggers the refresh this file exists to perform. The
    // result is deliberately ignored - this middleware decides nothing.
    await supabase.auth.getUser();
  } catch {
    // Fail open; see above.
  }
  return response;
}

export const config = { matcher: ['/((?!_next/|favicon|brand/).*)'] };
