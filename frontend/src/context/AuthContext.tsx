import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { ApiRequestError, apiFetch } from "../lib/api";
import {
  confirmSignUp,
  refreshSession,
  signInWithPassword,
  signUpWithPassword,
  type AuthSession,
} from "../lib/authClient";

const STORAGE_KEY = "ss_auth_session_v1";

interface AuthContextValue {
  session: AuthSession | null;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string) => Promise<void>;
  confirm: (email: string, code: string) => Promise<void>;
  signOut: () => void;
  authedFetch: <T>(
    path: string,
    opts?: { method?: string; body?: unknown },
  ) => Promise<T>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function readStoredSession(): AuthSession | null {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AuthSession;
    if (!parsed || !parsed.idToken) return null;
    return parsed;
  } catch {
    return null;
  }
}

function storeSession(session: AuthSession | null) {
  try {
    if (session) sessionStorage.setItem(STORAGE_KEY, JSON.stringify(session));
    else sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // storage unavailable: session stays in memory only
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<AuthSession | null>(() => readStoredSession());
  const sessionRef = useRef<AuthSession | null>(session);

  const updateSession = useCallback((next: AuthSession | null) => {
    sessionRef.current = next;
    setSession(next);
    storeSession(next);
  }, []);

  const signOut = useCallback(() => {
    updateSession(null);
  }, [updateSession]);

  const signIn = useCallback(
    async (email: string, password: string) => {
      const next = await signInWithPassword(email.trim(), password);
      updateSession(next);
    },
    [updateSession],
  );

  const signUp = useCallback(async (email: string, password: string) => {
    await signUpWithPassword(email.trim(), password);
  }, []);

  const confirm = useCallback(async (email: string, code: string) => {
    await confirmSignUp(email.trim(), code.trim());
  }, []);

  const ensureFreshSession = useCallback(async (): Promise<AuthSession> => {
    const current = sessionRef.current;
    if (!current) throw new Error("Please sign in to continue.");
    if (Date.now() < current.expiresAt - 60_000) return current;
    if (!current.refreshToken) {
      updateSession(null);
      throw new Error("Your session expired. Please sign in again.");
    }
    try {
      const next = await refreshSession(current.refreshToken);
      updateSession(next);
      return next;
    } catch {
      updateSession(null);
      throw new Error("Your session expired. Please sign in again.");
    }
  }, [updateSession]);

  const authedFetch = useCallback(
    async <T,>(path: string, opts?: { method?: string; body?: unknown }): Promise<T> => {
      const active = await ensureFreshSession();
      try {
        return await apiFetch<T>(path, {
          method: opts?.method,
          body: opts?.body,
          token: active.idToken,
        });
      } catch (err) {
        if (err instanceof ApiRequestError && err.status === 401 && active.refreshToken) {
          try {
            const next = await refreshSession(active.refreshToken);
            updateSession(next);
            return await apiFetch<T>(path, {
              method: opts?.method,
              body: opts?.body,
              token: next.idToken,
            });
          } catch {
            updateSession(null);
            throw new Error("Your session expired. Please sign in again.");
          }
        }
        throw err;
      }
    },
    [ensureFreshSession, updateSession],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      signIn,
      signUp,
      confirm,
      signOut,
      authedFetch,
    }),
    [session, signIn, signUp, confirm, signOut, authedFetch],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
