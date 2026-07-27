import {
  createContext,
  useContext,
  useEffect,
  useState,
  useCallback,
  ReactNode,
} from "react";
import { fetchMe, login as apiLogin, logout as apiLogout } from "@/api/auth";
import { setAuthFailureHandler } from "@/api/client";
import { tokenStore } from "@/lib/tokens";
import type { User } from "@/lib/types";

interface AuthCtx {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const Ctx = createContext<AuthCtx | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const clearSession = useCallback(() => {
    tokenStore.clear();
    setUser(null);
  }, []);

  // Register the axios auth-failure handler so refresh failures log the user out.
  useEffect(() => {
    setAuthFailureHandler(clearSession);
  }, [clearSession]);

  // On mount, restore the session if a token exists.
  useEffect(() => {
    (async () => {
      if (!tokenStore.access) {
        setLoading(false);
        return;
      }
      try {
        setUser(await fetchMe());
      } catch {
        clearSession();
      } finally {
        setLoading(false);
      }
    })();
  }, [clearSession]);

  const login = async (email: string, password: string) => {
    const pair = await apiLogin(email, password);
    tokenStore.set(pair.access_token, pair.refresh_token);
    setUser(await fetchMe());
  };

  const logout = async () => {
    const refresh = tokenStore.refresh;
    if (refresh) {
      try {
        await apiLogout(refresh);
      } catch {
        /* best-effort */
      }
    }
    clearSession();
  };

  return (
    <Ctx.Provider value={{ user, loading, login, logout }}>{children}</Ctx.Provider>
  );
}

export function useAuth(): AuthCtx {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
