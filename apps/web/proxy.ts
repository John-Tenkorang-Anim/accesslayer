/**
 * Pages with someone's documents need a sign-in. Without the sign-in cookie
 * the request goes to the sign-in page, which comes back here afterwards.
 *
 * Only the cookie's presence is checked here; the API decides whether it is
 * valid. The page's path is passed on so a page can send someone with an
 * expired sign-in back to it too (see lib/api.ts).
 */

import { type NextRequest, NextResponse } from "next/server";

import { PATH_HEADER, SESSION_COOKIE, signInHref } from "@/lib/session";

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (!request.cookies.has(SESSION_COOKIE)) {
    return NextResponse.redirect(new URL(signInHref(pathname + search), request.url));
  }
  const headers = new Headers(request.headers);
  headers.set(PATH_HEADER, pathname + search);
  return NextResponse.next({ request: { headers } });
}

export const config = {
  matcher: ["/workspace", "/documents/:path*", "/explorer", "/settings"],
};
