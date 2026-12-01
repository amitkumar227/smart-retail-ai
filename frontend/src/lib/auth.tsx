"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Business, TokenResponse, User, apiFetch } from "./api";

interface AuthContextValue {
  user: User | null;
  token: string | null;
  businesses: Business[];
  activeBusiness: Business | null;
  activeStoreId: string | null;
  loading: boolean;
  setActiveBusinessId: (id: string) => void;
  setActiveStoreId: (id: string | null) => void;
  loginWithTokens: (tokens: TokenResponse) => Promise<void>;
  refreshBusinesses: () => Promise<Business[]>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const TOKEN_KEY = "sr_access_token";
const REFRESH_KEY = "sr_refresh_token";
const BIZ_KEY = "sr_active_business_id";

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [businesses, setBusinesses] = useState<Business[]>([]);
  const [activeBusinessId, setActiveBusinessIdState] = useState<string | null>(null);
  const [activeStoreId, setActiveStoreId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadSession = useCallback(async (accessToken: string) => {
    const me = await apiFetch<User>("/auth/me", {}, { token: accessToken });
    const bizList = await apiFetch<Business[]>("/businesses", {}, { token: accessToken });
    setUser(me);
    setToken(accessToken);
    setBusinesses(bizList);

    const savedBiz = typeof window !== "undefined" ? localStorage.getItem(BIZ_KEY) : null;
    const chosen = bizList.find((b) => b.id === savedBiz) || bizList[0] || null;
    setActiveBusinessIdState(chosen ? chosen.id : null);
    setActiveStoreId(chosen?.stores[0]?.id || null);
  }, []);

  useEffect(() => {
    const stored = typeof window !== "undefined" ? localStorage.getItem(TOKEN_KEY) : null;
    if (!stored) {
      setLoading(false);
      return;
    }
    loadSession(stored)
      .catch(() => {
        localStorage.removeItem(TOKEN_KEY);
        localStorage.removeItem(REFRESH_KEY);
      })
      .finally(() => setLoading(false));
  }, [loadSession]);

  const setActiveBusinessId = (id: string) => {
    setActiveBusinessIdState(id);
    if (typeof window !== "undefined") {
      localStorage.setItem(BIZ_KEY, id);
    }
    const found = businesses.find((b) => b.id === id);
    setActiveStoreId(found?.stores[0]?.id || null);
  };

  const loginWithTokens = async (tokens: TokenResponse) => {
    if (typeof window !== "undefined") {
      localStorage.setItem(TOKEN_KEY, tokens.access_token);
      localStorage.setItem(REFRESH_KEY, tokens.refresh_token);
    }
    await loadSession(tokens.access_token);
  };

  const refreshBusinesses = async (): Promise<Business[]> => {
    if (!token) return [];
    const bizList = await apiFetch<Business[]>("/businesses", {}, { token });
    setBusinesses(bizList);
    if (!activeBusinessId && bizList.length > 0) {
      setActiveBusinessIdState(bizList[0].id);
      setActiveStoreId(bizList[0].stores[0]?.id || null);
    }
    return bizList;
  };

  const logout = () => {
    if (typeof window !== "undefined") {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(REFRESH_KEY);
      localStorage.removeItem(BIZ_KEY);
    }
    setUser(null);
    setToken(null);
    setBusinesses([]);
    setActiveBusinessIdState(null);
    setActiveStoreId(null);
  };

  const activeBusiness = businesses.find((b) => b.id === activeBusinessId) || null;

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        businesses,
        activeBusiness,
        activeStoreId,
        loading,
        setActiveBusinessId,
        setActiveStoreId,
        loginWithTokens,
        refreshBusinesses,
        logout,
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
