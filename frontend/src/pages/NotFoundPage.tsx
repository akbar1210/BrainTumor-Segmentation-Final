
import { Link } from "react-router-dom";

export default function NotFoundPage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-green-50 px-4 text-center">
      <h1 className="text-7xl font-bold text-green-800">
        404
      </h1>

      <h2 className="mt-4 text-2xl font-semibold text-green-950">
        Page not found
      </h2>

      <p className="mt-2 text-gray-600">
        Halaman yang kamu cari tidak tersedia.
      </p>

      <Link
        to="/login"
        className="mt-6 rounded-xl bg-green-800 px-6 py-3 font-semibold text-white"
      >
        Kembali ke Login
      </Link>
    </main>
  );
}
