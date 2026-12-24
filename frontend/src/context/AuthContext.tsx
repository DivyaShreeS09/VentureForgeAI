import { createContext, Fragment, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import * as api from "../services/api";
import { setStorageOwner } from "../services/storageScope";
import type { AuthUser, RegisterPayload, Role } from "../types/auth";

type AuthStatus = "loading" | "anonymous" | "authenticated";

interface AuthContextValue {
  status: AuthStatus;
  user: AuthUser | null;
  /** Set when the session check itself failed (backend unreachable), not when nobody is signed in. */
  error: string | null;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (payload: RegisterPayload) => Promise<void>;
  recover: (email: string, code: string, newPassword: string) => Promise<void>;
  /** A recovery code the person has not yet confirmed saving. It is shown once and the server
   * cannot show it again, so it lives here (above the remount) until acknowledged. */
  pendingRecoveryCode: string | null;
  acknowledgeRecoveryCode: () => void;
  signOut: () => Promise<void>;
  setRoles: (primary: Role, roles: Role[]) => Promise<void>;
  /** Forget the local session after the server has deleted the account. */
  forgetAccount: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/** Owns who is signed in. Everything below it is remounted when the account changes, so no
 * in-memory draft or cached venture can carry over from one account to the next. */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pendingRecoveryCode, setPendingRecoveryCode] = useState<string | null>(null);

  // Set during render (idempotent) so children remounted for a new account read the right bucket.
  setStorageOwner(user?.id ?? null);

  const clear = useCallback(() => {
    setPendingRecoveryCode(null);
    setUser(null);
    setStatus("anonymous");
  }, []);

  useEffect(() => {
    let cancelled = false;
    api.setUnauthorizedHandler(clear);
    api
      .getSession()
      .then((session) => {
        if (cancelled) return;
        setUser(session?.user ?? null);
        setStatus(session ? "authenticated" : "anonymous");
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Could not check your session.");
        setStatus("anonymous");
      });
    return () => {
      cancelled = true;
      api.setUnauthorizedHandler(null);
    };
  }, [clear]);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      error,
      async signIn(email, password) {
        const session = await api.login(email, password);
        setError(null);
        setUser(session.user);
        setStatus("authenticated");
      },
      async signUp(payload) {
        const session = await api.register(payload);
        setError(null);
        setUser(session.user);
        setStatus("authenticated");
        setPendingRecoveryCode(session.recovery_code ?? null);
      },
      async recover(email, code, newPassword) {
        const session = await api.recoverAccount(email, code, newPassword);
        setError(null);
        setUser(session.user);
        setStatus("authenticated");
        setPendingRecoveryCode(session.recovery_code ?? null);
      },
      async signOut() {
        try {
          await api.logout();
        } finally {
          clear();
        }
      },
      async setRoles(primary, roles) {
        setUser(await api.updateRoles(primary, roles));
      },
      forgetAccount: clear,
      pendingRecoveryCode,
      acknowledgeRecoveryCode: () => setPendingRecoveryCode(null),
    }),
    [status, user, error, clear, pendingRecoveryCode],
  );

  return (
    <AuthContext.Provider value={value}>
      <Fragment key={user?.id ?? "anonymous"}>{children}</Fragment>
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}

/** For chrome that may render outside an AuthProvider (the floating dock): null when absent. */
export function useOptionalAuth(): AuthContextValue | null {
  return useContext(AuthContext);
}
