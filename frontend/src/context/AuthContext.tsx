
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import type { ReactNode } from "react";

import { authApi } from "../services/api";

import type {
  AuthContextValue,
  LoginPayload,
  RegisterPayload,
  User,
} from "../types/auth";


const AuthContext = createContext<
  AuthContextValue | undefined
>(undefined);


interface AuthProviderProps {
  children: ReactNode;
}


export function AuthProvider({
  children,
}: AuthProviderProps) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const logout = useCallback(() => {
    localStorage.removeItem("access_token");
    setUser(null);
  }, []);

  const updateUser = useCallback((updatedUser: User) => {
    setUser(updatedUser);
  }, []);

  const login = useCallback(
    async (payload: LoginPayload) => {
      const tokenResponse = await authApi.login(payload);

      localStorage.setItem(
        "access_token",
        tokenResponse.access_token,
      );

      try {
        const currentUser = await authApi.me();
        setUser(currentUser);
      } catch (error) {
        localStorage.removeItem("access_token");
        setUser(null);
        throw error;
      }
    },
    [],
  );

  const register = useCallback(
    async (payload: RegisterPayload) => {
      await authApi.register(payload);
    },
    [],
  );

  useEffect(() => {
    let mounted = true;

    async function loadUser() {
      const token = localStorage.getItem("access_token");

      if (!token) {
        if (mounted) {
          setIsLoading(false);
        }

        return;
      }

      try {
        const currentUser = await authApi.me();

        if (mounted) {
          setUser(currentUser);
        }
      } catch {
        localStorage.removeItem("access_token");

        if (mounted) {
          setUser(null);
        }
      } finally {
        if (mounted) {
          setIsLoading(false);
        }
      }
    }

    void loadUser();

    return () => {
      mounted = false;
    };
  }, []);

  const value = useMemo(
    () => ({
      user,
      isLoading,
      isAuthenticated: Boolean(user),
      login,
      register,
      updateUser,
      logout,
    }),
    [
      user,
      isLoading,
      login,
      register,
      updateUser,
      logout,
    ],
  );

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}


export function useAuth() {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error(
      "useAuth must be used inside AuthProvider",
    );
  }

  return context;
}
