import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { clearSession, fetchMe, getStoredUser, login, register, storeSession } from "./api";
import type { User } from "./types";

type AuthState = {
  user: User | null;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string) => Promise<void>;
  signOut: () => void;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(() => getStoredUser());

  useEffect(() => {
    if (!getStoredUser()) return;
    fetchMe()
      .then(setUser)
      .catch(() => {
        clearSession();
        setUser(null);
      });
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      user,
      async signIn(email, password) {
        const session = await login(email, password);
        storeSession(session);
        setUser(session.user);
      },
      async signUp(email, password) {
        const session = await register(email, password);
        storeSession(session);
        setUser(session.user);
      },
      signOut() {
        clearSession();
        setUser(null);
      },
    }),
    [user],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
