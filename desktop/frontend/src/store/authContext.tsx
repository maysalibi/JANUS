import React, { createContext, useContext, useEffect, useState } from "react";
import { apiRequest, getAuthToken, setAuthToken } from "../services/api";
import { TRANSLATIONS } from "../i18n/translations";
import type { Locale, LoginResponse, UserProfile } from "../types";

interface AuthContextValue {
  user: UserProfile | null;
  loading: boolean;
  needsBootstrap: boolean;
  locale: Locale;
  setLocale: (loc: Locale) => void;
  t: (key: string) => string;
  login: (identifier: string, password: string) => Promise<void>;
  bootstrapAdmin: (payload: {
    username: string;
    email: string;
    full_name: string;
    password: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  hasPermission: (perm: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [needsBootstrap, setNeedsBootstrap] = useState(false);
  const [locale, setLocaleState] = useState<Locale>("en");

  const setLocale = (loc: Locale) => {
    setLocaleState(loc);
    document.documentElement.lang = loc;
    document.documentElement.dir = loc === "ar" ? "rtl" : "ltr";
  };

  const t = (key: string): string => {
    return TRANSLATIONS[locale]?.[key] || TRANSLATIONS.en[key] || key;
  };

  const refreshUser = async () => {
    try {
      const bs = await apiRequest<{ needs_bootstrap: boolean }>("/auth/bootstrap-status");
      setNeedsBootstrap(bs.needs_bootstrap);
      if (bs.needs_bootstrap) {
        setUser(null);
        setAuthToken(null);
        return;
      }
      if (!getAuthToken()) {
        setUser(null);
        return;
      }
      const me = await apiRequest<UserProfile>("/auth/me");
      setUser(me);
      if (me.preferred_locale && ["en", "fr", "ar"].includes(me.preferred_locale)) {
        setLocale(me.preferred_locale as Locale);
      }
    } catch {
      setUser(null);
      setAuthToken(null);
    }
  };

  useEffect(() => {
    refreshUser().finally(() => setLoading(false));
  }, []);

  const login = async (identifier: string, password: string) => {
    const res = await apiRequest<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ identifier, password }),
    });
    setAuthToken(res.access_token);
    setUser(res.user);
    setNeedsBootstrap(false);
  };

  const bootstrapAdmin = async (payload: {
    username: string;
    email: string;
    full_name: string;
    password: string;
  }) => {
    await apiRequest<UserProfile>("/auth/bootstrap", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    await login(payload.username, payload.password);
  };

  const logout = async () => {
    try {
      await apiRequest("/auth/logout", { method: "POST" });
    } catch {
      // ignore
    }
    setAuthToken(null);
    setUser(null);
  };

  const hasPermission = (perm: string) => {
    return Boolean(user?.permissions?.includes(perm));
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        needsBootstrap,
        locale,
        setLocale,
        t,
        login,
        bootstrapAdmin,
        logout,
        refreshUser,
        hasPermission,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
