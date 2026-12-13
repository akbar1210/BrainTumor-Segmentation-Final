
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";

import api from "../api/axios";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const logout = useCallback(() => {
    localStorage.removeItem("bt_access_token");
    setUser(null);
  }, []);

  const loadUser = useCallback(async () => {
    const token = localStorage.getItem("bt_access_token");

    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }

    try {
      const response = await api.get("/api/auth/me");
      setUser(response.data);
    } catch {
      localStorage.removeItem("bt_access_token");
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadUser();

    const handleExpired = () => {
      logout();
    };

    window.addEventListener("auth-expired", handleExpired);

    return () => {
      window.removeEventListener("auth-expired", handleExpired);
    };
  }, [loadUser, logout]);

  const login = async (email, password) => {
    const response = await api.post("/api/auth/login", {
      email,
      password,
    });

    localStorage.setItem(
      "bt_access_token",
      response.data.access_token
    );

    setUser(response.data.user);

    return response.data.user;
  };

  const register = async (fullName, email, password) => {
    const response = await api.post("/api/auth/register", {
      full_name: fullName,
      email,
      password,
    });

    return response.data;
  };

  const value = {
    user,
    loading,
    login,
    register,
    logout,
    reloadUser: loadUser,
  };

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error("useAuth harus digunakan di dalam AuthProvider");
  }

  return context;
}
