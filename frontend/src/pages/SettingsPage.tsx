import { useCallback, useEffect, useState } from "react";
import { Activity, Brain, RefreshCw, Save, SlidersHorizontal } from "lucide-react";
import { apiClient } from "../services/api";
import { getAIModelStatus } from "../services/segmentationApi";
import type { AIModelStatus } from "../services/segmentationApi";

const CONFIDENCE_KEY = "bts_default_yolo_confidence";
const OPACITY_KEY = "bts_default_overlay_opacity";

function readNumber(key: string, fallback: number): number {
  const value = Number(localStorage.getItem(key));
  return Number.isFinite(value) && value > 0 ? value : fallback;
}

export default function SettingsPage() {
  const [confidence, setConfidence] = useState(() => readNumber(CONFIDENCE_KEY, 0.25));
  const [opacity, setOpacity] = useState(() => readNumber(OPACITY_KEY, 0.65));
  const [saved, setSaved] = useState(false);
  const [apiStatus, setApiStatus] = useState<"checking" | "online" | "offline">("checking");
  const [modelStatus, setModelStatus] = useState<AIModelStatus | null>(null);
  const [checking, setChecking] = useState(false);

  const checkServices = useCallback(async () => {
    setChecking(true);
    setApiStatus("checking");
    try {
      await apiClient.get("/health/health", { timeout: 8000 });
      setApiStatus("online");
    } catch {
      setApiStatus("offline");
    }
    try {
      setModelStatus(await getAIModelStatus());
    } catch {
      setModelStatus(null);
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => { void checkServices(); }, [checkServices]);

  function savePreferences() {
    localStorage.setItem(CONFIDENCE_KEY, String(confidence));
    localStorage.setItem(OPACITY_KEY, String(opacity));
    setSaved(true);
    window.setTimeout(() => setSaved(false), 2500);
  }

  const apiBase = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api";

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-6 md:px-8">
      <div className="mx-auto max-w-6xl space-y-6">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div><p className="text-sm font-semibold uppercase tracking-wide text-blue-700">System / Configuration</p><h1 className="mt-1 text-2xl font-bold text-slate-900 md:text-3xl">Settings</h1><p className="mt-2 text-sm text-slate-600">Atur default analisis dan preferensi workspace. Preferensi disimpan pada browser yang sedang digunakan.</p></div>
          <button type="button" onClick={() => void checkServices()} disabled={checking} className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 disabled:opacity-50"><RefreshCw size={16} className={checking ? "animate-spin" : ""} /> Periksa layanan</button>
        </header>

        <div className="grid gap-5 lg:grid-cols-2">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center gap-2"><SlidersHorizontal size={19} className="text-blue-700"/><h2 className="font-semibold text-slate-900">Default segmentation preferences</h2></div>
            <div className="mt-5 space-y-6">
              <div><div className="flex items-center justify-between gap-3"><label htmlFor="default-confidence" className="text-sm font-medium text-slate-700">YOLO confidence threshold</label><strong className="text-sm tabular-nums text-slate-900">{confidence.toFixed(2)}</strong></div><input id="default-confidence" type="range" min="0.01" max="1" step="0.01" value={confidence} onChange={(event) => setConfidence(Number(event.target.value))} className="mt-3 w-full accent-blue-600"/><p className="mt-1 text-xs text-slate-500">Nilai ini digunakan sebagai nilai awal saat membuka Segmentation Workspace.</p></div>
              <div><div className="flex items-center justify-between gap-3"><label htmlFor="default-opacity" className="text-sm font-medium text-slate-700">Overlay opacity</label><strong className="text-sm tabular-nums text-slate-900">{Math.round(opacity * 100)}%</strong></div><input id="default-opacity" type="range" min="0.1" max="1" step="0.05" value={opacity} onChange={(event) => setOpacity(Number(event.target.value))} className="mt-3 w-full accent-blue-600"/><p className="mt-1 text-xs text-slate-500">Default transparansi overlay mask pada viewer.</p></div>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={savePreferences} className="inline-flex items-center gap-2 rounded-xl bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-800"><Save size={16}/> {saved ? "Tersimpan" : "Simpan preferensi"}</button>
                <button type="button" onClick={() => { setConfidence(0.25); setOpacity(0.65); localStorage.setItem(CONFIDENCE_KEY, "0.25"); localStorage.setItem(OPACITY_KEY, "0.65"); setSaved(true); }} className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700">Reset default</button>
              </div>
            </div>
          </section>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center gap-2"><Activity size={19} className="text-blue-700"/><h2 className="font-semibold text-slate-900">Service status</h2></div>
            <dl className="mt-5 space-y-3 text-sm">
              <div className="flex items-center justify-between gap-3 rounded-xl bg-slate-50 p-3"><dt className="text-slate-600">Backend API</dt><dd className={`font-semibold ${apiStatus === "online" ? "text-emerald-700" : apiStatus === "offline" ? "text-rose-700" : "text-slate-500"}`}>{apiStatus === "online" ? "Online" : apiStatus === "offline" ? "Offline" : "Checking"}</dd></div>
              <div className="rounded-xl bg-slate-50 p-3"><dt className="text-slate-600">API base URL</dt><dd className="mt-1 break-all font-mono text-xs text-slate-800">{apiBase}</dd></div>
              <div className="flex items-center justify-between gap-3 rounded-xl bg-slate-50 p-3"><dt className="text-slate-600">Model source</dt><dd className="font-semibold text-slate-800">{modelStatus?.source ?? "Unknown"}</dd></div>
              <div className="flex items-center justify-between gap-3 rounded-xl bg-slate-50 p-3"><dt className="text-slate-600">Compute device (API)</dt><dd className="font-semibold text-slate-800">{modelStatus?.device?.toUpperCase() ?? "Unknown"}</dd></div>
              <div className="flex items-center justify-between gap-3 rounded-xl bg-slate-50 p-3"><dt className="flex items-center gap-2 text-slate-600"><Brain size={15}/> AI runtime</dt><dd className="font-semibold text-slate-800">{modelStatus ? (modelStatus.ready ? "Loaded in API" : "Worker loads on demand") : "Unknown"}</dd></div>
            </dl>
            <p className="mt-4 text-xs leading-5 text-slate-500">Status model API dan inference worker berbeda karena worker berjalan pada proses Python terpisah. Pengaturan rahasia seperti HF_TOKEN, DATABASE_URL, dan kredensial Blomp tetap dikelola melalui environment backend, bukan disimpan di browser. Preferensi pada halaman ini hanya berlaku di browser/perangkat ini.</p>
          </section>
        </div>
      </div>
    </main>
  );
}
