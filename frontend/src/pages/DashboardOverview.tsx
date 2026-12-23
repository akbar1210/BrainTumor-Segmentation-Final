
import {
  useCallback,
  useEffect,
  useState,
} from "react";

import {
  Activity,
  ArrowRight,
  Brain,
  CheckCircle2,
  CircleAlert,
  Clock3,
  Database,
  FileImage,
  FlaskConical,
  RefreshCw,
  Scan,
  Server,
  SlidersHorizontal,
  Users,
  XCircle,
} from "lucide-react";

import { NavLink } from "react-router-dom";

import { isAxiosError } from "axios";

import { useAuth } from "../context/AuthContext";

import {
  dashboardApi,
} from "../services/dashboardApi";

import type {
  DashboardSummary,
  AIModelStatus,
  APIHealth,
  DashboardActivity,
} from "../services/dashboardApi";

/* =========================================================
   TYPES
========================================================= */

type LoadState = "loading" | "success" | "error";

interface DashboardData {
  summary: DashboardSummary | null;
  models: AIModelStatus | null;
  health: APIHealth | null;
  activity: DashboardActivity[];
}

interface DashboardRequestState {
  summary: LoadState;
  models: LoadState;
  health: LoadState;
  activity: LoadState;
}

const initialData: DashboardData = {
  summary: null,
  models: null,
  health: null,
  activity: [],
};

const initialRequestState: DashboardRequestState = {
  summary: "loading",
  models: "loading",
  health: "loading",
  activity: "loading",
};

/* =========================================================
   HELPERS
========================================================= */

function getErrorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail;

    if (typeof detail === "string") {
      return detail;
    }

    if (!error.response) {
      return "Tidak dapat terhubung ke backend.";
    }

    return `Request gagal (${error.response.status}).`;
  }

  if (error instanceof Error) {
    return error.message;
  }

  return "Terjadi kesalahan yang tidak diketahui.";
}

function formatRole(role?: string): string {
  if (!role) return "User";

  const roleLabels: Record<string, string> = {
    admin: "Administrator",
    researcher: "Researcher",
    examiner: "Examiner",
    annotator: "Annotator",
    viewer: "Viewer",
  };

  return roleLabels[role] ?? role;
}

function formatDevice(device?: string): string {
  if (!device) return "Unknown";

  return device.toUpperCase();
}

function formatActivityLabel(value: string): string {
  return value
    .replace(/[._]/g, " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

function formatActivityTime(value: string): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Waktu tidak tersedia";
  }

  return new Intl.DateTimeFormat("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

/* =========================================================
   STATUS INDICATOR
========================================================= */

function StatusIndicator({
  state,
  label,
}: {
  state: "success" | "error" | "unknown";
  label: string;
}) {
  const styles = {
    success: {
      icon: CheckCircle2,
      color: "text-emerald-600",
      background: "bg-emerald-50",
    },
    error: {
      icon: XCircle,
      color: "text-red-600",
      background: "bg-red-50",
    },
    unknown: {
      icon: CircleAlert,
      color: "text-amber-600",
      background: "bg-amber-50",
    },
  };

  const current = styles[state];
  const Icon = current.icon;

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold ${current.background} ${current.color}`}
    >
      <Icon size={14} />
      {label}
    </span>
  );
}

/* =========================================================
   STAT CARD
========================================================= */

function StatCard({
  title,
  value,
  description,
  icon: Icon,
  loading,
}: {
  title: string;
  value: number | string;
  description: string;
  icon: typeof Users;
  loading: boolean;
}) {
  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-medium text-slate-500">
            {title}
          </p>

          {loading ? (
            <div className="mt-3 h-9 w-20 animate-pulse rounded-lg bg-slate-100" />
          ) : (
            <p className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
              {value}
            </p>
          )}
        </div>

        <div className="rounded-xl bg-emerald-50 p-3 text-emerald-700">
          <Icon size={22} />
        </div>
      </div>

      <p className="mt-3 text-xs leading-5 text-slate-500">
        {description}
      </p>
    </article>
  );
}

/* =========================================================
   MODEL STATUS CARD
========================================================= */

function ModelStatusCard({
  name,
  framework,
  inputSize,
  loaded,
  error,
}: {
  name: string;
  framework: string;
  inputSize: string;
  loaded: boolean | null;
  error?: string | null;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="rounded-xl bg-emerald-100 p-2.5 text-emerald-800">
            <Brain size={21} />
          </div>

          <div>
            <h4 className="font-semibold text-slate-900">
              {name}
            </h4>

            <p className="mt-0.5 text-xs text-slate-500">
              {framework}
            </p>
          </div>
        </div>

        {loaded === null ? (
          <StatusIndicator
            state="unknown"
            label="Unknown"
          />
        ) : loaded ? (
          <StatusIndicator
            state="success"
            label="Loaded"
          />
        ) : (
          <StatusIndicator
            state="error"
            label="Not loaded"
          />
        )}
      </div>

      <div className="mt-4 border-t border-slate-200 pt-3">
        <p className="text-xs text-slate-500">
          Input configuration
        </p>

        <p className="mt-1 text-sm font-medium text-slate-800">
          {inputSize}
        </p>

        {error && (
          <p className="mt-2 break-words text-xs text-red-600">
            {error}
          </p>
        )}
      </div>
    </div>
  );
}

/* =========================================================
   SYSTEM STATUS ROW
========================================================= */

function SystemStatusRow({
  icon: Icon,
  title,
  description,
  state,
  statusLabel,
}: {
  icon: typeof Server;
  title: string;
  description: string;
  state: "success" | "error" | "unknown";
  statusLabel: string;
}) {
  return (
    <div className="flex items-center justify-between gap-3 py-3">
      <div className="flex min-w-0 items-center gap-3">
        <div className="rounded-lg bg-slate-100 p-2 text-slate-600">
          <Icon size={18} />
        </div>

        <div className="min-w-0">
          <p className="text-sm font-semibold text-slate-800">
            {title}
          </p>

          <p className="text-xs text-slate-500">
            {description}
          </p>
        </div>
      </div>

      <StatusIndicator
        state={state}
        label={statusLabel}
      />
    </div>
  );
}

/* =========================================================
   MAIN DASHBOARD
========================================================= */

export default function DashboardOverview() {
  const { user } = useAuth();

  const [data, setData] = useState<DashboardData>(
    initialData,
  );

  const [requestState, setRequestState] =
    useState<DashboardRequestState>(
      initialRequestState,
    );

  const [errors, setErrors] = useState({
    summary: "",
    models: "",
    health: "",
    activity: "",
  });

  const [lastUpdated, setLastUpdated] =
    useState<Date | null>(null);

  const [refreshing, setRefreshing] = useState(false);

  /* -------------------------------------------------------
     LOAD DASHBOARD DATA
  ------------------------------------------------------- */

  const loadDashboard = useCallback(async () => {
    setRefreshing(true);

    setRequestState({
      summary: "loading",
      models: "loading",
      health: "loading",
      activity: "loading",
    });

    setErrors({
      summary: "",
      models: "",
      health: "",
      activity: "",
    });

    const results = await Promise.allSettled([
      dashboardApi.getSummary(),
      dashboardApi.getModelStatus(),
      dashboardApi.getHealth(),
      dashboardApi.getRecentActivity(),
    ]);

    const [
      summaryResult,
      modelsResult,
      healthResult,
      activityResult,
    ] = results;

    if (summaryResult.status === "fulfilled") {
      setData((previous) => ({
        ...previous,
        summary: summaryResult.value,
      }));

      setRequestState((previous) => ({
        ...previous,
        summary: "success",
      }));
    } else {
      setRequestState((previous) => ({
        ...previous,
        summary: "error",
      }));

      setErrors((previous) => ({
        ...previous,
        summary: getErrorMessage(summaryResult.reason),
      }));
    }

    if (modelsResult.status === "fulfilled") {
      setData((previous) => ({
        ...previous,
        models: modelsResult.value,
      }));

      setRequestState((previous) => ({
        ...previous,
        models: "success",
      }));
    } else {
      setRequestState((previous) => ({
        ...previous,
        models: "error",
      }));

      setErrors((previous) => ({
        ...previous,
        models: getErrorMessage(modelsResult.reason),
      }));
    }

    if (healthResult.status === "fulfilled") {
      setData((previous) => ({
        ...previous,
        health: healthResult.value,
      }));

      setRequestState((previous) => ({
        ...previous,
        health: "success",
      }));
    } else {
      setRequestState((previous) => ({
        ...previous,
        health: "error",
      }));

      setErrors((previous) => ({
        ...previous,
        health: getErrorMessage(healthResult.reason),
      }));
    }

    if (activityResult.status === "fulfilled") {
      setData((previous) => ({
        ...previous,
        activity: activityResult.value,
      }));

      setRequestState((previous) => ({
        ...previous,
        activity: "success",
      }));
    } else {
      setRequestState((previous) => ({
        ...previous,
        activity: "error",
      }));

      setErrors((previous) => ({
        ...previous,
        activity: getErrorMessage(activityResult.reason),
      }));
    }

    if (results.some((result) => result.status === "fulfilled")) {
      setLastUpdated(new Date());
    }

    setRefreshing(false);
  }, []);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  /* -------------------------------------------------------
     DERIVED MODEL COUNTS
  ------------------------------------------------------- */

  const loadedModelCount = data.models
    ? [
        data.models.models?.attention_unet?.loaded,
        data.models.models?.yolo11_seg?.loaded,
      ].filter(Boolean).length
    : 0;

  const totalModelCount = data.models
    ? Object.keys(data.models.models ?? {}).length
    : 0;

  const backendHealthy =
    requestState.health === "success" &&
    data.health?.status === "healthy";

  const backendFailed =
    requestState.health === "error" ||
    (
      requestState.health === "success" &&
      data.health?.status !== "healthy"
    );

  const modelStatusUnknown =
    requestState.models === "error" ||
    data.models === null;

  /* -------------------------------------------------------
     RENDER
  ------------------------------------------------------- */

  return (
    <div className="space-y-6">
      {/* HEADER */}

      <section className="overflow-hidden rounded-2xl bg-gradient-to-r from-emerald-950 via-emerald-800 to-green-700 p-6 text-white shadow-sm sm:p-8">
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3 py-1.5 text-xs font-medium text-emerald-50">
              <FlaskConical size={14} />
              Research Workspace
            </div>

            <h1 className="mt-4 text-2xl font-bold sm:text-3xl">
              BrainTumor-Segmentation
            </h1>

            <p className="mt-2 max-w-2xl text-sm leading-6 text-emerald-50/90">
              Dashboard pemantauan data penelitian,
              MRI, hasil segmentasi, dan kesiapan model AI.
            </p>

            <div className="mt-4">
              <p className="text-sm text-emerald-100">
                Selamat datang,{" "}
                <strong className="text-white">
                  {user?.full_name ?? "Research User"}
                </strong>
              </p>

              <p className="mt-1 text-xs text-emerald-100/80">
                {formatRole(data.summary?.role ?? user?.role)}
                {data.summary?.role_description
                  ? ` — ${data.summary.role_description}`
                  : ""}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() => void loadDashboard()}
              disabled={refreshing}
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-white/30 bg-white/10 px-4 py-3 text-sm font-semibold text-white transition hover:bg-white/20 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <RefreshCw
                size={16}
                className={refreshing ? "animate-spin" : ""}
              />
              Refresh data
            </button>

            <NavLink
              to="/upload"
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-white px-4 py-3 text-sm font-semibold text-emerald-900 transition hover:bg-emerald-50"
            >
              <FileImage size={17} />
              Upload MRI
            </NavLink>
          </div>
        </div>
      </section>

      {/* SUMMARY ERROR */}

      {requestState.summary === "error" && (
        <div className="flex flex-col gap-3 rounded-xl border border-red-200 bg-red-50 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <CircleAlert
              size={19}
              className="mt-0.5 shrink-0 text-red-600"
            />

            <div>
              <p className="text-sm font-semibold text-red-800">
                Dashboard summary gagal dimuat
              </p>

              <p className="mt-1 text-xs text-red-700">
                {errors.summary}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => void loadDashboard()}
            className="text-sm font-semibold text-red-800 underline"
          >
            Coba lagi
          </button>
        </div>
      )}

      {/* STATISTICS */}

      <section>
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              Research Overview
            </h2>

            <p className="mt-1 text-sm text-slate-500">
              Statistik data yang dapat diakses oleh akun ini.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            title="Total Patients"
            value={data.summary?.total_patients ?? "—"}
            description="Jumlah pasien sesuai hak akses akun."
            icon={Users}
            loading={requestState.summary === "loading"}
          />

          <StatCard
            title="MRI Images"
            value={data.summary?.total_mri ?? "—"}
            description="Jumlah MRI yang terkait dengan pasien yang dapat diakses."
            icon={FileImage}
            loading={requestState.summary === "loading"}
          />

          <StatCard
            title="Segmentation Runs"
            value={data.summary?.total_segmentations ?? "—"}
            description="Jumlah hasil segmentasi yang tercatat."
            icon={Scan}
            loading={requestState.summary === "loading"}
          />

          <StatCard
            title="AI Models Loaded"
            value={
              modelStatusUnknown
                ? "—"
                : `${loadedModelCount}/${totalModelCount}`
            }
            description="Model yang berhasil dimuat oleh backend."
            icon={Brain}
            loading={requestState.models === "loading"}
          />
        </div>
      </section>

      {/* RECENT RESEARCH ACTIVITY */}

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
          <div>
            <h2 className="font-bold text-slate-900">
              Recent Research Activity
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              Aktivitas nyata yang tercatat di database berdasarkan akun dan hak akses.
            </p>
          </div>

          <NavLink
            to={user?.role === "admin" ? "/admin/audit-logs" : "/profile"}
            className="text-sm font-semibold text-emerald-700 hover:text-emerald-900"
          >
            {user?.role === "admin" ? "Buka audit trail" : "Buka profil"}
            <ArrowRight className="ml-1 inline" size={14} />
          </NavLink>
        </div>

        {requestState.activity === "loading" ? (
          <div className="mt-4 rounded-xl bg-slate-50 p-4 text-sm text-slate-500">
            Memuat aktivitas dari server...
          </div>
        ) : requestState.activity === "error" ? (
          <div className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            Aktivitas tidak dapat dimuat: {errors.activity}
          </div>
        ) : data.activity.length === 0 ? (
          <div className="mt-4 flex items-center gap-3 rounded-xl bg-slate-50 p-5">
            <Activity className="shrink-0 text-slate-400" size={22} />
            <div>
              <p className="text-sm font-semibold text-slate-700">
                Belum ada aktivitas tercatat
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Aktivitas akan muncul setelah tindakan berhasil disimpan oleh backend.
              </p>
            </div>
          </div>
        ) : (
          <ul className="mt-4 divide-y divide-slate-100">
            {data.activity.map((item) => (
              <li
                key={item.id}
                className="flex flex-col gap-2 py-3 sm:flex-row sm:items-start sm:justify-between"
              >
                <div className="flex min-w-0 items-start gap-3">
                  <div className="mt-0.5 rounded-lg bg-emerald-50 p-2 text-emerald-700">
                    <Activity size={16} />
                  </div>
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-slate-800">
                      {formatActivityLabel(item.action)}
                    </p>
                    <p className="mt-0.5 text-sm text-slate-600">
                      {item.description}
                    </p>
                    <p className="mt-1 text-xs text-slate-400">
                      {formatActivityLabel(item.entity_type)}
                      {" · "}
                      {item.actor_id
                        ? `Akun ${item.actor_id.slice(0, 8)}`
                        : "System"}
                    </p>
                  </div>
                </div>

                <time
                  className="shrink-0 text-xs text-slate-500 sm:pt-1"
                  dateTime={item.created_at}
                >
                  {formatActivityTime(item.created_at)}
                </time>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* MAIN CONTENT */}

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-3">
        {/* MODEL STATUS */}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm xl:col-span-2">
          <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
            <div>
              <h2 className="font-bold text-slate-900">
                AI Model Status
              </h2>

              <p className="mt-1 text-sm text-slate-500">
                Status aktual dari AI Model Manager backend.
              </p>
            </div>

            {data.models && (
              <span className="rounded-lg bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-700">
                Device: {formatDevice(data.models.device)}
              </span>
            )}
          </div>

          {requestState.models === "error" && (
            <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
              Status model tidak dapat diperoleh: {errors.models}
            </div>
          )}

          <div className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-2">
            <ModelStatusCard
              name="Attention U-Net"
              framework="TensorFlow / Keras"
              inputSize="512 × 512 × 3 · 4 classes"
              loaded={
                data.models
                  ? data.models.models?.attention_unet?.loaded ?? false
                  : null
              }
              error={
                data.models?.models?.attention_unet?.error
              }
            />

            <ModelStatusCard
              name="YOLO11-Seg"
              framework="PyTorch / Ultralytics"
              inputSize="640 × 640 · 3 classes"
              loaded={
                data.models
                  ? data.models.models?.yolo11_seg?.loaded ?? false
                  : null
              }
              error={
                data.models?.models?.yolo11_seg?.error
              }
            />
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-slate-500">
            <span>
              Model source:{" "}
              <strong className="text-slate-700">
                {data.models?.source ?? "Unknown"}
              </strong>
            </span>

            <span>
              Loaded:{" "}
              <strong className="text-slate-700">
                {modelStatusUnknown
                  ? "Unknown"
                  : `${loadedModelCount} of ${totalModelCount}`}
              </strong>
            </span>
          </div>
        </section>

        {/* SYSTEM STATUS */}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h2 className="font-bold text-slate-900">
              System Status
            </h2>

            <p className="mt-1 text-sm text-slate-500">
              Pemeriksaan layanan yang tersedia.
            </p>
          </div>

          <div className="mt-4 divide-y divide-slate-100">
            <SystemStatusRow
              icon={Activity}
              title="Frontend"
              description="Dashboard aktif di browser"
              state="success"
              statusLabel="Active"
            />

            <SystemStatusRow
              icon={Server}
              title="FastAPI Backend"
              description="Health endpoint"
              state={
                requestState.health === "loading"
                  ? "unknown"
                  : backendHealthy
                    ? "success"
                    : "error"
              }
              statusLabel={
                requestState.health === "loading"
                  ? "Checking"
                  : backendHealthy
                    ? "Healthy"
                    : "Unavailable"
              }
            />

            <SystemStatusRow
              icon={Brain}
              title="AI Model Manager"
              description="Model status endpoint"
              state={
                requestState.models === "loading"
                  ? "unknown"
                  : requestState.models === "success"
                    ? "success"
                    : "error"
              }
              statusLabel={
                requestState.models === "loading"
                  ? "Checking"
                  : requestState.models === "success"
                    ? "Responding"
                    : "Unavailable"
              }
            />

            <SystemStatusRow
              icon={Database}
              title="Neon PostgreSQL"
              description="SELECT 1 melalui backend health endpoint"
              state={
                requestState.health === "loading"
                  ? "unknown"
                  : data.health?.database === "healthy"
                    ? "success"
                    : data.health?.database === "unavailable"
                      ? "error"
                      : "unknown"
              }
              statusLabel={
                requestState.health === "loading"
                  ? "Checking"
                  : data.health?.database === "healthy"
                    ? "Healthy"
                    : data.health?.database === "unavailable"
                      ? "Unavailable"
                      : "Unknown"
              }
            />
          </div>

          {backendFailed && (
            <p className="mt-3 rounded-lg bg-red-50 p-3 text-xs text-red-700">
              {errors.health || "Backend tidak memberikan status healthy."}
            </p>
          )}

          {requestState.health === "success" && data.health && (
            <p className="mt-3 rounded-lg bg-emerald-50 p-3 text-xs text-emerald-800">
              {data.health.message}
            </p>
          )}
        </section>
      </div>

      {/* QUICK ACCESS */}

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div>
          <h2 className="font-bold text-slate-900">
            Research Workspace
          </h2>

          <p className="mt-1 text-sm text-slate-500">
            Akses fitur utama pengelolaan data dan analisis.
          </p>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <NavLink
            to="/patients"
            className="group flex items-center justify-between rounded-xl border border-slate-200 p-4 transition hover:border-emerald-300 hover:bg-emerald-50"
          >
            <div className="flex items-center gap-3">
              <Users className="text-emerald-700" size={20} />

              <span className="text-sm font-semibold text-slate-800">
                Patient Management
              </span>
            </div>

            <ArrowRight
              size={17}
              className="text-slate-400 transition group-hover:translate-x-1 group-hover:text-emerald-700"
            />
          </NavLink>

          <NavLink
            to="/upload"
            className="group flex items-center justify-between rounded-xl border border-slate-200 p-4 transition hover:border-emerald-300 hover:bg-emerald-50"
          >
            <div className="flex items-center gap-3">
              <FileImage className="text-emerald-700" size={20} />

              <span className="text-sm font-semibold text-slate-800">
                MRI Management
              </span>
            </div>

            <ArrowRight
              size={17}
              className="text-slate-400 transition group-hover:translate-x-1 group-hover:text-emerald-700"
            />
          </NavLink>

          <NavLink
            to="/preprocessing"
            className="group flex items-center justify-between rounded-xl border border-slate-200 p-4 transition hover:border-emerald-300 hover:bg-emerald-50"
          >
          <div className="flex items-center gap-3">
            <SlidersHorizontal
              className="text-emerald-700"
              size={20}
             />
            <span className="text-sm font-semibold text-slate-800">
              MRI Preprocessing
            </span>
          </div>
            <ArrowRight
              size={17}
              className="text-slate-400 transition group-hover:translate-x-1 group-hover:text-emerald-700"
            />
          </NavLink>

          <NavLink
            to="/segmentation"
            className="group flex items-center justify-between rounded-xl border border-slate-200 p-4 transition hover:border-emerald-300 hover:bg-emerald-50"
          >
            <div className="flex items-center gap-3">
              <Scan className="text-emerald-700" size={20} />

              <span className="text-sm font-semibold text-slate-800">
                Segmentation Workspace
              </span>
            </div>

            <ArrowRight
              size={17}
              className="text-slate-400 transition group-hover:translate-x-1 group-hover:text-emerald-700"
            />
          </NavLink>
        </div>
      </section>

      {/* RESEARCH NOTICE */}

      <div className="rounded-xl border border-amber-200 bg-amber-50 p-4">
        <div className="flex items-start gap-3">
          <Clock3
            size={18}
            className="mt-0.5 shrink-0 text-amber-700"
          />

          <div>
            <p className="text-sm font-semibold text-amber-900">
              Research and educational use
            </p>

            <p className="mt-1 text-xs leading-5 text-amber-800">
              Hasil segmentasi merupakan keluaran model penelitian
              dan tidak boleh dianggap sebagai diagnosis medis
              definitif tanpa validasi klinis yang sesuai.
            </p>
          </div>
        </div>
      </div>

      {/* FOOTER */}

      <div className="flex flex-col gap-1 border-t border-slate-200 pt-4 text-xs text-slate-400 sm:flex-row sm:items-center sm:justify-between">
        <span>
          BrainTumor-Segmentation Research Platform
        </span>

        <span>
          {lastUpdated
            ? `Last updated: ${lastUpdated.toLocaleString()}`
            : "Data not loaded"}
        </span>
      </div>
    </div>
  );
}
