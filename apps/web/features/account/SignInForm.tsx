"use client";

/**
 * Sign in, or create an account.
 *
 * Errors are said next to the field they concern and moved to, so a screen
 * reader hears them; the password managers' autocomplete hints are set for
 * both modes.
 */

import { useId, useRef, useState } from "react";

import { ApiError, account } from "@/lib/api";

type Mode = "signin" | "create";

const MIN_PASSWORD = 10;

export function SignInForm({
  next,
  allowSignup,
  initialMode,
  unavailable,
}: {
  next: string;
  allowSignup: boolean;
  initialMode: Mode;
  unavailable: boolean;
}) {
  const [mode, setMode] = useState<Mode>(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ field: "email" | "password" | null; text: string } | null>(
    null,
  );
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const ids = { email: useId(), password: useId(), hint: useId(), error: useId(), heading: useId() };
  const creating = mode === "create";

  function fail(field: "email" | "password" | null, text: string) {
    setError({ field, text });
    (field === "email" ? emailRef : passwordRef).current?.focus();
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!email.trim()) return fail("email", "Enter your email address.");
    if (!password) return fail("password", "Enter your password.");
    if (creating && password.length < MIN_PASSWORD) {
      return fail("password", `Use a password of at least ${MIN_PASSWORD} characters.`);
    }
    setBusy(true);
    setError(null);
    try {
      await (creating ? account.signUp : account.signIn)(email.trim(), password);
      // A full page load, so every page is fetched again as this account.
      window.location.assign(next);
    } catch (err) {
      const text = err instanceof ApiError ? err.message : "Something went wrong. Please try again.";
      const field = err instanceof ApiError && err.status === 422 && /email/i.test(text) ? "email" : "password";
      fail(err instanceof ApiError && err.status === 409 ? "email" : field, text);
      setBusy(false);
    }
  }

  function switchMode(to: Mode) {
    setMode(to);
    setError(null);
    setPassword("");
    headingRef.current?.focus();
  }

  const describe = (field: "email" | "password", hint?: string) =>
    [hint, error?.field === field ? ids.error : null].filter(Boolean).join(" ") || undefined;

  return (
    <form className="card auth-card stack" onSubmit={submit} aria-labelledby={ids.heading} noValidate>
      <div>
        <h1 id={ids.heading} ref={headingRef} tabIndex={-1}>
          {creating ? "Create your account" : "Sign in"}
        </h1>
        <p className="hint">Your documents, notes and highlights are visible only to you.</p>
      </div>

      {unavailable && (
        <p className="notice" role="alert">
          AccessLayer’s server can’t be reached right now. Try again in a moment.
        </p>
      )}

      <div className="auth-field">
        <label htmlFor={ids.email} className="field-label">
          Email
        </label>
        <input
          id={ids.email}
          ref={emailRef}
          type="email"
          name="email"
          autoComplete={creating ? "email" : "username"}
          autoCapitalize="none"
          spellCheck={false}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          aria-invalid={error?.field === "email" ? true : undefined}
          aria-describedby={describe("email")}
        />
      </div>

      <div className="auth-field">
        <label htmlFor={ids.password} className="field-label">
          Password
        </label>
        {creating && (
          <p id={ids.hint} className="hint">
            At least {MIN_PASSWORD} characters.
          </p>
        )}
        <input
          id={ids.password}
          ref={passwordRef}
          type="password"
          name="password"
          autoComplete={creating ? "new-password" : "current-password"}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          aria-invalid={error?.field === "password" ? true : undefined}
          aria-describedby={describe("password", creating ? ids.hint : undefined)}
        />
      </div>

      {error && (
        <p id={ids.error} className="error-text" role="alert">
          {error.text}
        </p>
      )}

      <button type="submit" className="button auth-submit" aria-disabled={busy}>
        {busy ? (creating ? "Creating…" : "Signing in…") : creating ? "Create account" : "Sign in"}
      </button>

      {allowSignup ? (
        <p className="auth-switch">
          {creating ? "Already have an account?" : "New to AccessLayer?"}{" "}
          <button
            type="button"
            className="text-button"
            onClick={() => switchMode(creating ? "signin" : "create")}
          >
            {creating ? "Sign in" : "Create an account"}
          </button>
        </p>
      ) : (
        <p className="auth-switch hint">Accounts on this server are made by its owner.</p>
      )}
    </form>
  );
}
