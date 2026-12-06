/** The sign-in cookie, set by the API (HttpOnly: scripts never see its value). */
export const SESSION_COOKIE = "accesslayer_session";
/** The page being rendered, passed from proxy.ts to server requests. */
export const PATH_HEADER = "x-accesslayer-path";

/** The sign-in page, returning to `next` afterwards. Only paths on this site are kept. */
export function signInHref(next?: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//")
    ? `/signin?next=${encodeURIComponent(next)}`
    : "/signin";
}
