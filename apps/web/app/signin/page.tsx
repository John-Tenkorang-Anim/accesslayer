import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { Brand } from "@/components/Brand";
import { SignInForm } from "@/features/account/SignInForm";
import { server } from "@/lib/serverApi";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Sign in" };

type Props = { searchParams: Promise<{ next?: string; mode?: string }> };

/** Where to go after signing in: a page on this site, never the landing page. */
function destination(next: string | undefined): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next === "/") return "/workspace";
  return next;
}

export default async function SignInPage({ searchParams }: Props) {
  const { next, mode } = await searchParams;
  const target = destination(next);
  if (await server.me()) redirect(target);
  const config = await server.config().catch(() => null);
  const allowSignup = config?.allow_signup ?? true;

  return (
    <div className="auth-page">
      <header className="auth-header">
        <Brand />
      </header>
      <main id="main" className="auth-main" tabIndex={-1}>
        <SignInForm
          next={target}
          allowSignup={allowSignup}
          initialMode={mode === "create" && allowSignup ? "create" : "signin"}
          unavailable={config === null}
        />
      </main>
    </div>
  );
}
