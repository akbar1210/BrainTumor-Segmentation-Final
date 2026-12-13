import { useState } from "react";
import axios from "axios";
import { Link, useNavigate } from "react-router-dom";
import { Eye, EyeOff, LoaderCircle } from "lucide-react";
import toast from "react-hot-toast";

import AuthLayout from "../components/layout/AuthLayout";
import { useAuth } from "../context/AuthContext";

function getRegisterErrorMessage(error: unknown): string {
  if (!axios.isAxiosError(error)) {
    return "Terjadi kesalahan. Silakan coba kembali.";
  }

  // Backend tidak dapat dihubungi
  if (!error.response) {
    return "Tidak dapat terhubung ke server. Pastikan backend FastAPI sedang berjalan.";
  }

  const status = error.response.status;
  const responseData = error.response.data;

  // FastAPI biasanya mengirim detail error di properti detail
  const detail = responseData?.detail;

  if (typeof detail === "string") {
    return detail;
  }

  // Menangani validasi FastAPI dengan status 422
  if (Array.isArray(detail)) {
    return detail
      .map((item: { msg?: string; loc?: (string | number)[] }) => {
        const field = item.loc?.at(-1);
        const message = item.msg || "Data tidak valid";

        return field
          ? `${String(field)}: ${message}`
          : message;
      })
      .join(". ");
  }

  // Menangani pesan error alternatif
  if (typeof responseData?.message === "string") {
    return responseData.message;
  }

  if (status === 400) {
    return "Data registrasi tidak valid atau email sudah digunakan.";
  }

  if (status === 409) {
    return "Email sudah terdaftar. Silakan gunakan email lain.";
  }

  if (status === 422) {
    return "Format data registrasi tidak sesuai dengan ketentuan server.";
  }

  if (status === 500) {
    return "Terjadi kesalahan pada server. Periksa log backend.";
  }

  return `Registrasi gagal. Server mengembalikan status ${status}.`;
}

export default function RegisterPage() {
  const navigate = useNavigate();
  const { register } = useAuth();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] =
    useState(false);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(
    event: React.FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();
    setError("");

    const trimmedName = fullName.trim();
    const trimmedEmail = email.trim();

    if (!trimmedName) {
      setError("Nama lengkap wajib diisi.");
      return;
    }

    if (!trimmedEmail) {
      setError("Email wajib diisi.");
      return;
    }

    if (password.length < 8) {
      setError("Password minimal 8 karakter.");
      return;
    }

    if (password !== confirmPassword) {
      setError("Konfirmasi password tidak sama.");
      return;
    }

    try {
      setLoading(true);

      await register({
        full_name: trimmedName,
        email: trimmedEmail,
        password,
      });

      toast.success("Registrasi berhasil. Silakan login.");

      navigate("/login", {
        replace: true,
      });
    } catch (error: unknown) {
      console.error("REGISTER ERROR:", error);

      const errorMessage = getRegisterErrorMessage(error);

      setError(errorMessage);
      toast.error(errorMessage);
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthLayout
      title="Create an account"
      description="Buat akun Examiner untuk mengelola workspace penelitian milik sendiri."
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {/* Error Message */}
        {error && (
          <div className="auth-error" role="alert">
            {error}
          </div>
        )}

        {/* Full Name */}
        <div>
          <label
            htmlFor="fullName"
            className="mb-2 block text-sm font-medium text-green-950"
          >
            Full name
          </label>

          <input
            id="fullName"
            type="text"
            className="form-input"
            autoComplete="name"
            placeholder="Nama lengkap"
            value={fullName}
            onChange={(event) =>
              setFullName(event.target.value)
            }
            required
            maxLength={120}
            disabled={loading}
          />
        </div>

        {/* Email */}
        <div>
          <label
            htmlFor="registerEmail"
            className="mb-2 block text-sm font-medium text-green-950"
          >
            Email
          </label>

          <input
            id="registerEmail"
            type="email"
            className="form-input"
            autoComplete="email"
            placeholder="researcher@example.com"
            value={email}
            onChange={(event) =>
              setEmail(event.target.value)
            }
            required
            disabled={loading}
          />
        </div>

        {/* Password */}
        <div>
          <label
            htmlFor="registerPassword"
            className="mb-2 block text-sm font-medium text-green-950"
          >
            Password
          </label>

          <div className="relative">
            <input
              id="registerPassword"
              type={showPassword ? "text" : "password"}
              className="form-input pr-12"
              autoComplete="new-password"
              placeholder="Minimal 8 karakter"
              value={password}
              onChange={(event) =>
                setPassword(event.target.value)
              }
              minLength={8}
              required
              disabled={loading}
            />

            <button
              type="button"
              onClick={() =>
                setShowPassword((previous) => !previous)
              }
              className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-500 transition-colors hover:text-green-700"
              aria-label={
                showPassword
                  ? "Sembunyikan password"
                  : "Tampilkan password"
              }
              aria-pressed={showPassword}
              disabled={loading}
            >
              {showPassword ? (
                <EyeOff size={20} />
              ) : (
                <Eye size={20} />
              )}
            </button>
          </div>
        </div>

        {/* Confirm Password */}
        <div>
          <label
            htmlFor="confirmPassword"
            className="mb-2 block text-sm font-medium text-green-950"
          >
            Confirm password
          </label>

          <div className="relative">
            <input
              id="confirmPassword"
              type={
                showConfirmPassword ? "text" : "password"
              }
              className="form-input pr-12"
              autoComplete="new-password"
              placeholder="Ulangi password"
              value={confirmPassword}
              onChange={(event) =>
                setConfirmPassword(event.target.value)
              }
              required
              disabled={loading}
            />

            <button
              type="button"
              onClick={() =>
                setShowConfirmPassword((previous) => !previous)
              }
              className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-500 transition-colors hover:text-green-700"
              aria-label={
                showConfirmPassword
                  ? "Sembunyikan konfirmasi password"
                  : "Tampilkan konfirmasi password"
              }
              aria-pressed={showConfirmPassword}
              disabled={loading}
            >
              {showConfirmPassword ? (
                <EyeOff size={20} />
              ) : (
                <Eye size={20} />
              )}
            </button>
          </div>
        </div>

        {/* Submit Button */}
        <button
          type="submit"
          className="primary-button"
          disabled={loading}
        >
          {loading ? (
            <>
              <LoaderCircle
                className="animate-spin"
                size={18}
              />
              Creating account...
            </>
          ) : (
            "Create account"
          )}
        </button>

        {/* Login Link */}
        <p className="text-center text-sm text-gray-600">
          Sudah punya akun?{" "}
          <Link
            to="/login"
            className="font-semibold text-green-700 hover:underline"
          >
            Sign in
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
