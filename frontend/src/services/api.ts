
import axios from "axios";

import type {
  LoginPayload,
  RegisterPayload,
  TokenResponse,
  User,
  ProfileResponse,
  ProfileUpdatePayload,
  ChangePasswordPayload,
  ProfileActivity,
} from "../types/auth";

// ============================================================
// API CONFIGURATION
// ============================================================

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  "http://127.0.0.1:8000/api";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
  timeout: 20000,
});

// ============================================================
// REQUEST INTERCEPTOR
// Attach Bearer Token
// ============================================================

apiClient.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem("access_token");

    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }

    return config;
  },
  (error) => {
    return Promise.reject(error);
  },
);

// ============================================================
// AUTHENTICATION API
// ============================================================

export const authApi = {
  register: async (
    payload: RegisterPayload,
  ): Promise<User> => {
    const response = await apiClient.post<User>(
      "/auth/register",
      payload,
    );

    return response.data;
  },

  login: async (
    payload: LoginPayload,
  ): Promise<TokenResponse> => {
    const response = await apiClient.post<TokenResponse>(
      "/auth/login",
      payload,
    );

    return response.data;
  },

  me: async (): Promise<User> => {
    const response = await apiClient.get<User>(
      "/auth/me",
    );

    return response.data;
  },

  // Best-effort recovery. Failure must not invalidate authentication.
  recoverWorker: async (): Promise<unknown> => {
    const response = await apiClient.post(
      "/ai/inference/worker-recovery",
      {},
      { timeout: 15000 },
    );
    return response.data;
  },

  // Revoke the current access token on the backend. The caller should
  // clear local authentication state even if this request fails.
  logout: async (token: string): Promise<{ message: string }> => {
    const response = await apiClient.post<{ message: string }>(
      "/auth/logout",
      {},
      { headers: { Authorization: `Bearer ${token}` } },
    );

    return response.data;
  },
};

// ============================================================
// PROFILE API
// ============================================================

export const profileApi = {
  // ----------------------------------------------------------
  // GET CURRENT USER PROFILE
  // GET /api/profile/me
  // ----------------------------------------------------------

  getMe: async (): Promise<ProfileResponse> => {
    const response = await apiClient.get<ProfileResponse>(
      "/profile/me",
    );

    return response.data;
  },

  // ----------------------------------------------------------
  // UPDATE CURRENT USER PROFILE
  // PATCH /api/profile/me
  // ----------------------------------------------------------

  updateMe: async (
    payload: ProfileUpdatePayload,
  ): Promise<ProfileResponse> => {
    const response = await apiClient.patch<ProfileResponse>(
      "/profile/me",
      payload,
    );

    return response.data;
  },

  // ----------------------------------------------------------
  // CHANGE CURRENT USER PASSWORD
  // POST /api/profile/change-password
  // ----------------------------------------------------------

  changePassword: async (
    payload: ChangePasswordPayload,
  ): Promise<{ message: string }> => {
    const response = await apiClient.post<{
      message: string;
    }>(
      "/profile/change-password",
      payload,
    );

    return response.data;
  },

  // ----------------------------------------------------------
  // GET CURRENT USER ACTIVITIES
  // GET /api/profile/activity
  // ----------------------------------------------------------

  getActivity: async (): Promise<ProfileActivity[]> => {
    const response = await apiClient.get<ProfileActivity[]>(
      "/profile/activity",
    );

    return response.data;
  },
};

// ============================================================
// RESPONSE INTERCEPTOR
// Global API Error Handling
// ============================================================

apiClient.interceptors.response.use(
  (response) => response,

  (error: unknown) => {
    if (!axios.isAxiosError(error)) {
      console.error("Unexpected API error:", error);
      return Promise.reject(error);
    }

    const status = error.response?.status;

    // --------------------------------------------------------
    // 401 - Unauthorized
    // --------------------------------------------------------

    if (status === 401) {
      const hasToken = Boolean(
        localStorage.getItem("access_token"),
      );

      if (hasToken) {
        localStorage.removeItem("access_token");

        const isAuthPage =
          window.location.pathname === "/login" ||
          window.location.pathname === "/register";

        if (!isAuthPage) {
          window.location.assign("/login");
        }
      }
    }

    // --------------------------------------------------------
    // 403 - Forbidden
    // --------------------------------------------------------

    if (status === 403) {
      console.error(
        "Forbidden: insufficient permissions",
        error.response?.data,
      );
    }

    // --------------------------------------------------------
    // 422 - Validation Error
    // --------------------------------------------------------

    if (status === 422) {
      console.error(
        "Validation error:",
        error.response?.data?.detail,
      );
    }

    // --------------------------------------------------------
    // 500 - Internal Server Error
    // --------------------------------------------------------

    if (typeof status === "number" && status >= 500) {
      console.error(
        "Server error:",
        error.response?.data?.detail ||
          error.response?.data ||
          "Internal server error",
      );
    }

    // --------------------------------------------------------
    // NETWORK / CONNECTION ERROR
    // --------------------------------------------------------

    if (!error.response) {
      console.error(
        "Network error: unable to connect to the API server.",
        error.message,
      );
    }

    return Promise.reject(error);
  },
);
