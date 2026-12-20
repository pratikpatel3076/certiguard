import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { getMe, getToken, login as apiLogin, LOGOUT_EVENT, setToken, type Role, type User } from "./api";

interface AuthState {
  user: User | null;
  /** true until a saved login has been checked with the server */
  checking: boolean;
  login: (email: string, password: string) => Promise<User>;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(!!getToken());

  useEffect(() => {
    if (!getToken()) return;
    getMe().then(setUser).catch(() => setToken(null)).finally(() => setChecking(false));
  }, []);

  useEffect(() => {
    const onLogout = () => setUser(null);
    window.addEventListener(LOGOUT_EVENT, onLogout);
    return () => window.removeEventListener(LOGOUT_EVENT, onLogout);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const u = await apiLogin(email, password);
    setUser(u);
    return u;
  }, []);
  const logout = useCallback(() => { setToken(null); setUser(null); }, []);

  return <AuthContext.Provider value={{ user, checking, login, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}

export const ROLE_LABEL: Record<Role, string> = {
  institution: "Institution", student: "Student", employer: "Employer", admin: "Admin",
};

/** Where each role lands after logging in. */
export const HOME: Record<Role, string> = {
  institution: "/issue", student: "/my-certificates", employer: "/employer", admin: "/audit",
};
