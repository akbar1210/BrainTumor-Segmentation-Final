
import type { ReactNode } from "react";
import { Brain, ShieldCheck } from "lucide-react";

interface AuthLayoutProps {
  children: ReactNode;
  title: string;
  description: string;
}

export default function AuthLayout({
  children,
  title,
  description,
}: AuthLayoutProps) {
  return (
    <main className="auth-background min-h-screen px-4 py-10">
      <div className="mx-auto grid min-h-[85vh] max-w-6xl items-center gap-10 lg:grid-cols-2">
        <section className="hidden lg:block">
          <div className="mb-8 flex items-center gap-3">
            <div className="rounded-2xl bg-green-800 p-3 text-white">
              <Brain size={30} />
            </div>

            <div>
              <h1 className="text-2xl font-bold text-green-950">
                BrainTumor
                <span className="text-green-700">
                  -Segmentation
                </span>
              </h1>

              <p className="text-sm text-green-800">
                MRI Research Platform
              </p>
            </div>
          </div>

          <h2 className="max-w-xl text-5xl font-bold leading-tight text-green-950">
            Advanced Brain MRI
            <span className="text-green-700">
              {" "}Segmentation Research
            </span>
          </h2>

          <p className="mt-6 max-w-lg leading-8 text-green-900/70">
            A research platform for organizing MRI data,
            managing segmentation models, and evaluating
            experimental results.
          </p>

          <div className="mt-10 flex items-center gap-3 rounded-2xl border border-green-200 bg-white/70 p-5">
            <ShieldCheck className="text-green-700" />

            <p className="text-sm text-green-900">
              Secure access for authorized research users.
            </p>
          </div>
        </section>

        <section className="mx-auto w-full max-w-md">
          <div className="auth-card rounded-3xl border border-green-100 bg-white p-7 sm:p-9">
            <div className="mb-7 lg:hidden">
              <div className="mb-3 inline-flex rounded-xl bg-green-800 p-3 text-white">
                <Brain />
              </div>

              <h1 className="text-xl font-bold text-green-950">
                BrainTumor-Segmentation
              </h1>
            </div>

            <h2 className="text-2xl font-bold text-green-950">
              {title}
            </h2>

            <p className="mt-2 text-sm leading-6 text-gray-500">
              {description}
            </p>

            <div className="mt-7">
              {children}
            </div>
          </div>

          <p className="mt-6 text-center text-xs text-gray-500">
            BrainTumor-Segmentation · Research Platform
          </p>
        </section>
      </div>
    </main>
  );
}
