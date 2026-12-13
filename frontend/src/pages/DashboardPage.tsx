
import { Link } from "react-router-dom";
import { Brain, LogOut } from "lucide-react";

import { useAuth } from "../context/AuthContext";

export default function DashboardPage() {
  const { user, logout } = useAuth();

  return (
    <main className="min-h-screen bg-green-50">
      <header className="flex items-center justify-between border-b border-green-100 bg-white px-6 py-5">
        <div className="flex items-center gap-3">
          <Brain className="text-green-800" />

          <h1 className="font-bold text-green-950">
            BrainTumor-Segmentation
          </h1>
        </div>

        <button
          onClick={logout}
          className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-2 text-sm font-medium text-red-700"
        >
          <LogOut size={17} />
          Logout
        </button>
      </header>

      <section className="mx-auto max-w-6xl px-6 py-10">
        <h2 className="text-3xl font-bold text-green-950">
          Research Dashboard
        </h2>

        <p className="mt-2 text-gray-600">
          Selamat datang, {user?.full_name}.
        </p>

        <div className="mt-8 rounded-2xl border border-green-100 bg-white p-6">
          <p className="text-sm text-gray-500">
            Account
          </p>

          <p className="mt-1 font-semibold text-green-950">
            {user?.email}
          </p>

          <p className="mt-3 text-sm text-gray-500">
            Role: {user?.role}
          </p>

          <Link
            to="/login"
            className="mt-5 inline-block text-sm text-green-700 underline"
          >
            Login page
          </Link>
        </div>
      </section>
    </main>
  );
}
