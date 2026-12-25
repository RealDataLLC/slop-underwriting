"use client";

import { createContext, useContext, useEffect, useState } from "react";
import type { User } from "@supabase/supabase-js";
import { Loader2 } from "lucide-react";
import { supabase } from "@/lib/supabase";

const UserContext = createContext<User | null>(null);

/** The signed-in user's id. Only valid inside AuthGate. */
export function useUserId(): string {
  const user = useContext(UserContext);
  if (!user) throw new Error("useUserId must be used inside AuthGate");
  return user.id;
}

type Access = "checking" | "allowed" | "denied" | "error";

/**
 * Shows the app only to its users. This is for a clear screen, not for
 * security: the database and storage policies are what refuse everyone else.
 */
export function AuthGate({ children }: { children: React.ReactNode }) {
  // undefined = session not read yet
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [access, setAccess] = useState<Access>("checking");
  const userId = user?.id;

  useEffect(() => {
    const { data } = supabase.auth.onAuthStateChange((_event, session) => {
      setUser(session?.user ?? null);
    });
    return () => data.subscription.unsubscribe();
  }, []);

  // The Supabase project is shared, so a session may belong to another app.
  useEffect(() => {
    if (!userId) return;
    let current = true;
    setAccess("checking");
    supabase
      .from("profiles")
      .select("id")
      .eq("id", userId)
      .maybeSingle()
      .then(({ data, error }) => {
        if (!current) return;
        if (error) console.error(error);
        setAccess(error ? "error" : data ? "allowed" : "denied");
      });
    return () => {
      current = false;
    };
  }, [userId]);

  if (user === null) return <SignIn />;
  if (user === undefined || access === "checking") {
    return (
      <div className="flex flex-1 items-center justify-center py-24">
        <Loader2 className="w-6 h-6 text-accent animate-spin" />
      </div>
    );
  }
  if (access !== "allowed") {
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-3 py-24 text-sm">
        <p>
          {access === "denied"
            ? `${user.email} does not have access to Slop.`
            : "Could not check your access. Reload to try again."}
        </p>
        <SignOutButton />
      </div>
    );
  }
  return <UserContext.Provider value={user}>{children}</UserContext.Provider>;
}

export function AccountMenu() {
  const user = useContext(UserContext);
  return (
    <div className="flex items-center gap-3 text-xs text-muted">
      <span>{user?.email}</span>
      <SignOutButton />
    </div>
  );
}

function SignOutButton() {
  return (
    <button
      onClick={() => supabase.auth.signOut({ scope: "local" })}
      className="text-xs text-accent hover:underline"
    >
      Sign out
    </button>
  );
}

function SignIn() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) setError(error.message);
    setBusy(false);
  }

  const field =
    "w-full px-3 py-2 rounded-md border border-border bg-card text-sm focus:outline-none focus:ring-2 focus:ring-accent/30";

  return (
    <div className="flex flex-1 items-center justify-center px-6 py-24">
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-sm space-y-4 rounded-xl border border-border bg-card p-6"
      >
        <h1 className="text-lg font-semibold">Sign in to Slop</h1>
        <label className="block space-y-1 text-sm">
          <span>Email</span>
          <input
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className={field}
          />
        </label>
        <label className="block space-y-1 text-sm">
          <span>Password</span>
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className={field}
          />
        </label>
        {error && (
          <p role="alert" className="text-sm text-red-600">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-md bg-accent px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </div>
  );
}
