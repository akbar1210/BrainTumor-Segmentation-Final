import { useCallback, useEffect, useState } from "react";
import { Activity, Brain, Database, RefreshCw, Server, ShieldCheck, DownloadCloud, Power } from "lucide-react";
import { getAIModelStatus, loadAIModels } from "../services/segmentationApi";
import type { AIModelStatus } from "../services/segmentationApi";
import { getModelRegistry, registerDefaultModels, setModelRegistryActive } from "../services/modelRegistryApi";
import type { ModelRegistryEntry } from "../services/modelRegistryApi";
import { useAuth } from "../context/AuthContext";

const MODEL_REFERENCE = [
  { key: "attention_unet" as const, name: "Attention U-Net", framework: "TensorFlow / Keras", repository: "Yohan1200/braintumor-attention-unet-model", artifact: "model.keras", input: "512 × 512 × 3 RGB", output: "4 semantic labels: Background, Glioma, Meningioma, Pituitary" },
  { key: "yolo11_seg" as const, name: "YOLO11-Seg", framework: "PyTorch / Ultralytics", repository: "Yohan1200/braintumor-yolo11-model", artifact: "best.pt", input: "640 × 640 × 3 RGB", output: "3 instance classes mapped to application IDs 1–3" },
];

function messageOf(error: unknown): string {
  if (typeof error === "object" && error !== null && "response" in error) {
    const response = (error as { response?: { data?: { detail?: string } } }).response;
    if (response?.data?.detail) return response.data.detail;
  }
  return error instanceof Error ? error.message : "Operasi model registry gagal.";
}

export default function ModelRegistryPage() {
  const { user } = useAuth();
  const canManage = user?.role === "admin";
  const [entries, setEntries] = useState<ModelRegistryEntry[]>([]);
  const [runtime, setRuntime] = useState<AIModelStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [runtimeError, setRuntimeError] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [registryResult, runtimeResult] = await Promise.allSettled([getModelRegistry(), getAIModelStatus()]);
      if (registryResult.status === "fulfilled") setEntries(registryResult.value);
      else setError(messageOf(registryResult.reason));
      if (runtimeResult.status === "fulfilled") {
        setRuntime(runtimeResult.value);
        setRuntimeError("");
      } else {
        setRuntime(null);
        setRuntimeError(messageOf(runtimeResult.reason));
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  async function handleRegisterDefaults() {
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await registerDefaultModels();
      setEntries(result.items);
      setNotice(result.created ? `${result.created} model default berhasil didaftarkan.` : "Model default sudah terdaftar; konfigurasi yang ada dipertahankan.");
    } catch (err) { setError(messageOf(err)); }
    finally { setBusy(false); }
  }

  async function handleLoadApiModels() {
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await loadAIModels();
      setRuntime(result);
      setNotice("Model berhasil dimuat pada proses API. Inference worker tetap memuat model pada prosesnya sendiri.");
    } catch (err) { setError(messageOf(err)); }
    finally { setBusy(false); }
  }

  async function handleToggle(entry: ModelRegistryEntry) {
    setBusy(true); setError("");
    try {
      const updated = await setModelRegistryActive(entry.id, !entry.is_active);
      setEntries((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (err) { setError(messageOf(err)); }
    finally { setBusy(false); }
  }

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-6 md:px-8">
      <div className="mx-auto max-w-7xl space-y-6">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-sm font-semibold uppercase tracking-wide text-blue-700">System / AI Models</p>
            <h1 className="mt-1 text-2xl font-bold text-slate-900 md:text-3xl">Model Registry</h1>
            <p className="mt-2 max-w-3xl text-sm text-slate-600">Daftar model yang tersimpan di database, sumber artefak Hugging Face, konfigurasi input/output, status aktif untuk eksperimen, dan status runtime proses API.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => void refresh()} disabled={loading || busy} className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 disabled:opacity-50"><RefreshCw size={16} className={loading ? "animate-spin" : ""}/> Refresh</button>
            {canManage && <button type="button" onClick={() => void handleRegisterDefaults()} disabled={busy} className="inline-flex items-center gap-2 rounded-xl border border-blue-200 bg-blue-50 px-4 py-2.5 text-sm font-semibold text-blue-800 disabled:opacity-50"><Database size={16}/> Register default models</button>}
            {canManage && <button type="button" onClick={() => void handleLoadApiModels()} disabled={busy} className="inline-flex items-center gap-2 rounded-xl bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50"><DownloadCloud size={16}/> Load in API</button>}
          </div>
        </header>

        {error && <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div>}
        {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{notice}</div>}
        {runtimeError && <div role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">Runtime status API belum tersedia: {runtimeError}. Data registry database tetap dapat ditampilkan.</div>}

        <section className="grid gap-4 md:grid-cols-3">
          <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><div className="flex items-center gap-2 text-slate-500"><Server size={18}/><span className="text-sm">Compute device (API)</span></div><p className="mt-2 text-xl font-bold text-slate-900">{runtime?.device?.toUpperCase() ?? "—"}</p></article>
          <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><div className="flex items-center gap-2 text-slate-500"><Brain size={18}/><span className="text-sm">Model source</span></div><p className="mt-2 text-xl font-bold text-slate-900">{runtime?.source ?? "—"}</p></article>
          <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><div className="flex items-center gap-2 text-slate-500"><Activity size={18}/><span className="text-sm">Database registry entries</span></div><p className="mt-2 text-xl font-bold text-slate-900">{entries.length}</p></article>
        </section>

        <section className="grid gap-5 xl:grid-cols-2">
          {MODEL_REFERENCE.map((model) => {
            const status = runtime?.models[model.key];
            const entry = entries.find((item) => item.model_name.toLowerCase().replaceAll(" ", "") === model.name.toLowerCase().replaceAll(" ", ""));
            return <article key={model.key} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-3"><div className="flex items-center gap-3"><span className="rounded-xl bg-blue-50 p-3 text-blue-700"><Brain size={24}/></span><div><h2 className="text-lg font-bold text-slate-900">{model.name}</h2><p className="text-sm text-slate-500">{model.framework}</p></div></div><span className={`rounded-full px-3 py-1 text-xs font-semibold ${status?.loaded ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`}>{status?.loaded ? "Loaded in API" : "Not loaded in API"}</span></div>
              <dl className="mt-5 grid gap-3 text-sm sm:grid-cols-2">
                <div className="rounded-xl bg-slate-50 p-3"><dt className="text-xs text-slate-500">Artifact</dt><dd className="mt-1 font-semibold text-slate-800">{model.artifact}</dd></div>
                <div className="rounded-xl bg-slate-50 p-3"><dt className="text-xs text-slate-500">Input</dt><dd className="mt-1 font-semibold text-slate-800">{model.input}</dd></div>
                <div className="rounded-xl bg-slate-50 p-3 sm:col-span-2"><dt className="text-xs text-slate-500">Hugging Face repository</dt><dd className="mt-1 break-all font-semibold text-slate-800">{model.repository}</dd></div>
                <div className="rounded-xl bg-slate-50 p-3 sm:col-span-2"><dt className="text-xs text-slate-500">Output</dt><dd className="mt-1 text-slate-800">{model.output}</dd></div>
                <div className="rounded-xl bg-slate-50 p-3 sm:col-span-2"><dt className="text-xs text-slate-500">Registry record</dt><dd className="mt-1 text-slate-800">{entry ? `${entry.model_type} · ${entry.model_format} · ${entry.input_width}×${entry.input_height}×${entry.input_channels}` : "Belum terdaftar di database. Gunakan Register default models."}</dd><dd className="mt-1 break-all text-xs text-slate-500">{entry?.model_path ?? ""}</dd></div>
                <div className="flex items-center justify-between rounded-xl bg-slate-50 p-3 sm:col-span-2"><div><dt className="text-xs text-slate-500">Status registry</dt><dd className="mt-1 font-semibold text-slate-800">{entry ? entry.is_active ? "Active for experiments" : "Inactive" : "Not registered"}</dd></div>{entry && canManage && <button type="button" disabled={busy} onClick={() => void handleToggle(entry)} className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 disabled:opacity-50"><Power size={14}/>{entry.is_active ? "Deactivate" : "Activate"}</button>}</div>
                {status?.error && <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800 sm:col-span-2">{status.error}</div>}
              </dl>
            </article>;
          })}
        </section>
        <div className="rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-900"><div className="flex items-start gap-2"><ShieldCheck size={18} className="mt-0.5 shrink-0"/><p>Registry aktif dipakai untuk referensi eksperimen. Status “Loaded in API” hanya mencerminkan proses API; inference worker adalah proses terpisah dan memuat model saat menerima job. Menekan “Load in API” tidak menggantikan kebutuhan menjalankan worker.</p></div></div>
        {loading && <p className="text-sm text-slate-500">Memuat data registry…</p>}
      </div>
    </main>
  );
}
