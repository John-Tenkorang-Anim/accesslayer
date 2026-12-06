"use client";

/** Who is signed in, and signing out. Sits at the foot of the sidebar. */

import { LogOut } from "lucide-react";
import { useEffect, useState } from "react";

import { account } from "@/lib/api";

export function AccountMenu() {
  const [email, setEmail] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    account
      .me()
      .then((me) => setEmail(me.email))
      .catch(() => setEmail(null));
  }, []);

  if (!email) return null;

  async function signOut() {
    setBusy(true);
    try {
      await account.signOut();
    } finally {
      window.location.assign("/signin");
    }
  }

  return (
    <div className="sidebar-account">
      <p className="sidebar-account-email" title={email}>
        <span className="visually-hidden">Signed in as </span>
        {email}
      </p>
      <button type="button" className="tool-button" onClick={() => void signOut()} disabled={busy}>
        <LogOut size={15} aria-hidden="true" />
        Sign out
      </button>
    </div>
  );
}
