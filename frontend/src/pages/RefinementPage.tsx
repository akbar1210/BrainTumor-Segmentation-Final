import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  AlertCircle,
  CheckCircle2,
  FileImage,
  History,
  LoaderCircle,
  RefreshCw,
  Wand2,
} from "lucide-react";

import SegmentationEditor from "../components/segmentation/SegmentationEditor";

import {
  getPatients,
  getPatientMRI,
  getMRIImageBlob,
  getSegmentationHistory,
  getSegmentationDetail,
  saveSegmentationResult,
  updateSegmentationResult,
} from "../services/segmentationApi";

import type {
  PatientSummary,
  MRIImage,
} from "../types/segmentation";

import type {
  SegmentationRecord,
  SegmentationDetail,
  SegmentationUpdatePayload,
  SegmentationSavePayload,
  SegmentationParameters,
  SegmentationLabelSchema,
} from "../types/segmentationStorage";

import type { ComponentProps } from "react";

/* =========================================================
   TYPES
========================================================= */

type EditorSaveHandler = ComponentProps<
  typeof SegmentationEditor
>["onSave"];

type EditorStatistics = Parameters<EditorSaveHandler>[1];

type SelectOption = {
  id: string;
  label: string;
};

/* =========================================================
   HELPERS
========================================================= */

function asRecord(value: unknown): Record<string, unknown> {
  if (value && typeof value === "object") {
    return value as Record<string, unknown>;
  }

  return {};
}

function getPatientLabel(patient: PatientSummary): string {
  const item = asRecord(patient);

  const name =
    item.full_name ??
    item.name ??
    item.patient_name ??
    item.subject_label;

  const code =
    item.patient_code ??
    item.medical_record_number ??
    item.code;

  if (name && code) return `${String(code)} — ${String(name)}`;
  if (name) return String(name);

  return `Patient ${String(item.id ?? "").slice(0, 8)}`;
}

function getMRIName(mri: MRIImage): string {
  const item = asRecord(mri);

  const name =
    item.original_filename ??
    item.filename ??
    item.stored_filename ??
    item.file_name ??
    item.name;

  return name
    ? String(name)
    : `MRI ${String(item.id ?? "").slice(0, 8)}`;
}

function getHistoryLabel(record: SegmentationRecord): string {
  const model = String(record.model_name ?? "unknown").replaceAll("_", " ");
  const resultType = String(record.result_type ?? "result");
  const version = Number(record.version ?? 1);
  const date = record.created_at
    ? new Date(record.created_at).toLocaleString("id-ID")
    : "Tanggal tidak tersedia";

  return `${model} · ${resultType} · v${version} · ${date}`;
}

function getErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof Error && error.message) {
    return error.message;
  }

  const item = asRecord(error);
  const response = asRecord(item.response);
  const data = asRecord(response.data);

  if (typeof data.detail === "string") return data.detail;
  if (typeof data.message === "string") return data.message;

  return fallback;
}

function getStoredMask(detail: SegmentationDetail): string | null {
  const value = detail.mask_png_base64;

  if (typeof value !== "string" || value.trim().length === 0) {
    return null;
  }

  return value;
}

function normalizeBase64(value: string): string {
  return value.replace(/^data:image\/png;base64,/i, "");
}

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "—";

  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

/* =========================================================
   PAGE
========================================================= */

interface RefinementPageProps {
  mode?: "refinement" | "polygon";
}

export default function RefinementPage({
  mode = "refinement",
}: RefinementPageProps) {
  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [mriImages, setMriImages] = useState<MRIImage[]>([]);
  const [history, setHistory] = useState<SegmentationRecord[]>([]);

  const [selectedPatientId, setSelectedPatientId] = useState("");
  const [selectedMRIId, setSelectedMRIId] = useState("");
  const [selectedHistoryId, setSelectedHistoryId] = useState("");

  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [editorOpen, setEditorOpen] = useState(false);
  const [creatingNewPolygon, setCreatingNewPolygon] = useState(false);
  const [editorTitle, setEditorTitle] = useState(
    mode === "polygon" ? "Polygon Editor" : "Mask Refinement",
  );

  const [initialMask, setInitialMask] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] =
    useState<SegmentationDetail | null>(null);

  const [loadingPatients, setLoadingPatients] = useState(true);
  const [loadingMRI, setLoadingMRI] = useState(false);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [saving, setSaving] = useState(false);

  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const selectedPatient = useMemo(
    () => patients.find((patient) => patient.id === selectedPatientId) ?? null,
    [patients, selectedPatientId],
  );

  const selectedMRI = useMemo(
    () => mriImages.find((image) => image.id === selectedMRIId) ?? null,
    [mriImages, selectedMRIId],
  );

  const selectedHistory = useMemo(
    () => history.find((record) => record.id === selectedHistoryId) ?? null,
    [history, selectedHistoryId],
  );

  const patientOptions = useMemo<SelectOption[]>(
    () =>
      patients.map((patient) => ({
        id: patient.id,
        label: getPatientLabel(patient),
      })),
    [patients],
  );

  const mriOptions = useMemo<SelectOption[]>(
    () =>
      mriImages.map((image) => ({
        id: image.id,
        label: getMRIName(image),
      })),
    [mriImages],
  );

  /* -------------------------------------------------------
     LOAD PATIENTS
  ------------------------------------------------------- */

  const loadPatients = useCallback(async () => {
    setLoadingPatients(true);
    setError(null);

    try {
      const result = await getPatients();
      setPatients(result);

      setSelectedPatientId((current) => {
        if (current && result.some((item) => item.id === current)) {
          return current;
        }

        return result[0]?.id ?? "";
      });
    } catch (err) {
      setError(getErrorMessage(err, "Gagal memuat daftar pasien."));
    } finally {
      setLoadingPatients(false);
    }
  }, []);

  useEffect(() => {
    void loadPatients();
  }, [loadPatients]);

  /* -------------------------------------------------------
     LOAD MRI FOR SELECTED PATIENT
  ------------------------------------------------------- */

  useEffect(() => {
    let active = true;

    async function loadMRI() {
      if (!selectedPatientId) {
        setMriImages([]);
        setSelectedMRIId("");
        setHistory([]);
        setSelectedHistoryId("");
        return;
      }

      setLoadingMRI(true);
      setError(null);

      try {
        const result = await getPatientMRI(selectedPatientId);

        if (!active) return;

        setMriImages(result);
        setSelectedMRIId((current) => {
          if (current && result.some((item) => item.id === current)) {
            return current;
          }

          return result[0]?.id ?? "";
        });
      } catch (err) {
        if (active) {
          setMriImages([]);
          setSelectedMRIId("");
          setError(getErrorMessage(err, "Gagal memuat MRI pasien."));
        }
      } finally {
        if (active) setLoadingMRI(false);
      }
    }

    void loadMRI();

    return () => {
      active = false;
    };
  }, [selectedPatientId]);

  /* -------------------------------------------------------
     LOAD MRI PREVIEW
  ------------------------------------------------------- */

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;

    async function loadPreview() {
      if (!selectedMRIId) {
        setPreviewUrl(null);
        return;
      }

      setLoadingPreview(true);

      try {
        const blob = await getMRIImageBlob(selectedMRIId);

        if (!active) return;

        objectUrl = URL.createObjectURL(blob);
        setPreviewUrl(objectUrl);
      } catch (err) {
        if (active) {
          setPreviewUrl(null);
          setError(getErrorMessage(err, "Gagal memuat preview MRI."));
        }
      } finally {
        if (active) setLoadingPreview(false);
      }
    }

    void loadPreview();

    return () => {
      active = false;

      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [selectedMRIId]);

  /* -------------------------------------------------------
     LOAD SEGMENTATION HISTORY
  ------------------------------------------------------- */

  const loadHistory = useCallback(async () => {
    if (!selectedMRIId) {
      setHistory([]);
      setSelectedHistoryId("");
      setSelectedDetail(null);
      return;
    }

    setLoadingHistory(true);
    setError(null);

    try {
      const result = await getSegmentationHistory(selectedMRIId);

      setHistory(result);
      setSelectedHistoryId((current) => {
        if (current && result.some((item) => item.id === current)) {
          return current;
        }

        return result[0]?.id ?? "";
      });
    } catch (err) {
      setHistory([]);
      setSelectedHistoryId("");
      setSelectedDetail(null);
      setError(getErrorMessage(err, "Gagal memuat riwayat segmentasi."));
    } finally {
      setLoadingHistory(false);
    }
  }, [selectedMRIId]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  /* -------------------------------------------------------
     LOAD SELECTED RESULT DETAIL
  ------------------------------------------------------- */

  useEffect(() => {
    let active = true;

    async function loadDetail() {
      if (!selectedHistoryId) {
        setSelectedDetail(null);
        setInitialMask(null);
        return;
      }

      setLoadingDetail(true);

      try {
        const detail = await getSegmentationDetail(selectedHistoryId);

        if (!active) return;

        setSelectedDetail(detail);
        setInitialMask(getStoredMask(detail));
      } catch (err) {
        if (active) {
          setSelectedDetail(null);
          setInitialMask(null);
          setError(getErrorMessage(err, "Gagal memuat detail mask."));
        }
      } finally {
        if (active) setLoadingDetail(false);
      }
    }

    void loadDetail();

    return () => {
      active = false;
    };
  }, [selectedHistoryId]);

  /* -------------------------------------------------------
     OPEN EDITOR
  ------------------------------------------------------- */

  const handleOpenEditor = useCallback(() => {
    if (!previewUrl) {
      setError("Preview MRI belum tersedia.");
      return;
    }

    if (mode !== "polygon" && (!selectedHistoryId || !selectedDetail || !initialMask)) {
      setError("Pilih hasil segmentasi yang memiliki mask sebelum melakukan refinement.");
      return;
    }

    if (mode === "polygon" && (!selectedHistoryId || !selectedDetail || !initialMask)) {
      setCreatingNewPolygon(true);
      setInitialMask(null);
    } else {
      setCreatingNewPolygon(false);
    }

    setError(null);
    setMessage(null);
    setEditorTitle(
      `${mode === "polygon" ? "Polygon Editing" : "Refinement"} — ${selectedMRI ? getMRIName(selectedMRI) : "MRI"} — ${selectedHistory?.model_name ?? "Segmentation"}`,
    );
    setEditorOpen(true);
  }, [
    previewUrl,
    selectedHistoryId,
    selectedDetail,
    initialMask,
    selectedMRI,
    selectedHistory,
    mode,
  ]);

  const handleOpenBlankPolygon = useCallback(() => {
    if (!previewUrl || !selectedMRIId || loadingPreview) {
      setError("Pilih pasien dan MRI, lalu tunggu preview selesai dimuat.");
      return;
    }
    if (saving) return;
    setError(null);
    setMessage(null);
    setCreatingNewPolygon(true);
    setInitialMask(null);
    setEditorTitle(`New polygon annotation — ${selectedMRI ? getMRIName(selectedMRI) : "MRI"}`);
    setEditorOpen(true);
  }, [previewUrl, selectedMRIId, loadingPreview, saving, selectedMRI]);

  /* -------------------------------------------------------
     SAVE REFINED MASK
  ------------------------------------------------------- */

  const handleSaveRefinement: EditorSaveHandler = useCallback(
    async (maskBase64, statistics: EditorStatistics) => {
      if (mode !== "polygon" && (!selectedHistoryId || !selectedDetail)) {
        throw new Error("Tidak ada hasil segmentasi yang dipilih untuk diperbarui.");
      }
      if (mode === "polygon" && !selectedMRIId) {
        throw new Error("Pilih MRI sebelum menyimpan polygon.");
      }

      if (!maskBase64 || maskBase64.trim().length === 0) {
        throw new Error("Mask hasil refinement kosong.");
      }

      setSaving(true);
      setError(null);
      setMessage(null);

      try {
        if (mode === "polygon" && (creatingNewPolygon || !selectedHistoryId || !selectedDetail)) {
          const payload: SegmentationSavePayload = {
            image_id: selectedMRIId,
            model_name: "manual",
            result_type: "manual",
            mask_png_base64: normalizeBase64(maskBase64),
            class_statistics: { editor_statistics: statistics },
            parameters: {
              label_schema: "with_background",
              source_label_schema: "with_background",
              num_classes: 4,
              class_mapping: {
                "0": "Background",
                "1": "Glioma",
                "2": "Meningioma",
                "3": "Pituitary",
              },
              annotation_source: "polygon_editor",
              editor_statistics: statistics,
            },
            inference_time_ms: 0,
            confidence: 1,
          };
          const saved = await saveSegmentationResult(payload);
          setEditorOpen(false);
          setCreatingNewPolygon(false);
          await loadHistory();
          setSelectedHistoryId(saved.id);
          const detail = await getSegmentationDetail(saved.id);
          setSelectedDetail(detail);
          setInitialMask(getStoredMask(detail));
          setMessage("Polygon berhasil dibuat dari MRI asli dan disimpan sebagai anotasi manual baru.");
          return;
        }

        const previousParameters =
          (selectedDetail!.parameters ?? {}) as SegmentationParameters;

        const nextParameters: SegmentationParameters = {
          ...previousParameters,
          // Preserve the actual source mask schema. In particular,
          // Attention U-Net is binary foreground and class ID 1 is NOT Glioma.
          label_schema: statistics.label_schema as SegmentationLabelSchema,
          source_label_schema:
            statistics.source_label_schema as SegmentationLabelSchema,
          num_classes: statistics.class_count,
          class_mapping: statistics.class_mapping as SegmentationParameters["class_mapping"],
          refinement: {
            ...(asRecord(previousParameters.refinement)),
            source: "refinement_workspace",
            updated_at: new Date().toISOString(),
            semantic_mask_format: statistics.refinement.format,
            label_schema: statistics.label_schema,
          },
        };

        const payload: SegmentationUpdatePayload = {
          mask_png_base64: normalizeBase64(maskBase64),
          class_statistics: {
            ...(selectedDetail!.class_statistics ?? {}),
            refinement_statistics: statistics,
            refinement: {
              updated_at: new Date().toISOString(),
              source_result_id: selectedHistoryId,
            },
          },
          parameters: nextParameters,
        };

        const savedRecord = await updateSegmentationResult(
          selectedHistoryId,
          payload,
        );

        setEditorOpen(false);
        setSelectedHistoryId(savedRecord.id);
        setMessage(
          selectedDetail!.model_name === "manual"
            ? "Anotasi berhasil diperbarui sebagai versi edited."
            : "Revisi prediksi berhasil disimpan sebagai anotasi edited terpisah. Prediksi AI asli tetap dipertahankan.",
        );

        await loadHistory();

        const refreshedDetail = await getSegmentationDetail(savedRecord.id);
        setSelectedDetail(refreshedDetail);
        setInitialMask(getStoredMask(refreshedDetail));
      } catch (err) {
        const messageText = getErrorMessage(
          err,
          "Gagal menyimpan hasil refinement.",
        );

        setError(messageText);
        throw new Error(messageText);
      } finally {
        setSaving(false);
      }
    },
    [selectedHistoryId, selectedDetail, loadHistory, mode, creatingNewPolygon, selectedMRIId],
  );

  const handleCloseEditor = useCallback(() => {
    if (saving) return;
    setEditorOpen(false);
    setCreatingNewPolygon(false);
  }, [saving]);

  const handleMRIChange = (value: string) => {
    setSelectedMRIId(value);
    setSelectedHistoryId("");
    setSelectedDetail(null);
    setInitialMask(null);
    setMessage(null);
    setError(null);
  };

  const handlePatientChange = (value: string) => {
    setSelectedPatientId(value);
    setSelectedMRIId("");
    setSelectedHistoryId("");
    setSelectedDetail(null);
    setInitialMask(null);
    setMessage(null);
    setError(null);
  };

  const canOpenEditor =
    Boolean(previewUrl) &&
    (mode === "polygon" || (Boolean(selectedHistoryId) && Boolean(initialMask))) &&
    !loadingPreview &&
    !loadingDetail;

  /* -------------------------------------------------------
     RENDER
  ------------------------------------------------------- */

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-6 md:px-8">
      <div className="mx-auto max-w-7xl space-y-6">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-sm font-semibold uppercase tracking-wide text-emerald-700">
              BrainTumor-Segmentation
            </p>
            <h1 className="mt-1 text-2xl font-bold text-slate-900 md:text-3xl">
              {mode === "polygon" ? "Polygon Editor" : "Mask Refinement Tools"}
            </h1>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
              {mode === "polygon"
                ? "Pilih MRI dan hasil segmentasi tersimpan. Editor akan dibuka dalam mode polygon sehingga kamu dapat menggambar kontur langsung, menggeser vertex, menerapkan bentuk ke mask, dan mengekspor GeoJSON."
                : "Pilih pasien, citra MRI, dan hasil segmentasi yang sudah tersimpan. Perbaiki mask menggunakan editor. Jika sumbernya prediksi AI, hasil simpan menjadi anotasi manual terpisah dan prediksi asli tetap dipertahankan."}
            </p>
          </div>

          <button
            type="button"
            onClick={() => {
              void loadPatients();
              void loadHistory();
            }}
            disabled={loadingPatients || loadingHistory}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshCw
              size={16}
              className={
                loadingPatients || loadingHistory ? "animate-spin" : ""
              }
            />
            Refresh
          </button>
        </header>

        {error && (
          <div
            role="alert"
            className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800"
          >
            <AlertCircle size={18} className="mt-0.5 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {message && (
          <div
            role="status"
            className="flex items-start gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800"
          >
            <CheckCircle2 size={18} className="mt-0.5 shrink-0" />
            <span>{message}</span>
          </div>
        )}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center gap-2">
            <FileImage size={19} className="text-emerald-700" />
            <h2 className="font-semibold text-slate-900">
              Data Selection
            </h2>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            <div>
              <label
                htmlFor="refinement-patient"
                className="mb-2 block text-sm font-medium text-slate-700"
              >
                Patient
              </label>
              <select
                id="refinement-patient"
                value={selectedPatientId}
                onChange={(event) => handlePatientChange(event.target.value)}
                disabled={loadingPatients || patients.length === 0}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-3 text-sm text-slate-800 outline-none focus:border-emerald-500 focus:ring-2 focus:ring-emerald-100 disabled:bg-slate-100"
              >
                {patients.length === 0 && (
                  <option value="">
                    {loadingPatients ? "Memuat pasien..." : "Tidak ada pasien"}
                  </option>
                )}
                {patientOptions.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="refinement-mri"
                className="mb-2 block text-sm font-medium text-slate-700"
              >
                MRI Image
              </label>
              <select
                id="refinement-mri"
                value={selectedMRIId}
                onChange={(event) => handleMRIChange(event.target.value)}
                disabled={loadingMRI || mriImages.length === 0}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-3 text-sm text-slate-800 outline-none focus:border-emerald-500 focus:ring-2 focus:ring-emerald-100 disabled:bg-slate-100"
              >
                {mriImages.length === 0 && (
                  <option value="">
                    {loadingMRI ? "Memuat MRI..." : "Tidak ada MRI"}
                  </option>
                )}
                {mriOptions.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="refinement-history"
                className="mb-2 block text-sm font-medium text-slate-700"
              >
                Segmentation Result
              </label>
              <select
                id="refinement-history"
                value={selectedHistoryId}
                onChange={(event) => setSelectedHistoryId(event.target.value)}
                disabled={loadingHistory || history.length === 0}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-3 text-sm text-slate-800 outline-none focus:border-emerald-500 focus:ring-2 focus:ring-emerald-100 disabled:bg-slate-100"
              >
                {history.length === 0 && (
                  <option value="">
                    {loadingHistory
                      ? "Memuat riwayat..."
                      : "Belum ada hasil segmentasi"}
                  </option>
                )}
                {history.map((record) => (
                  <option key={record.id} value={record.id}>
                    {getHistoryLabel(record)}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {selectedPatient && (
            <p className="mt-3 text-xs text-slate-500">
              Pasien dipilih: {getPatientLabel(selectedPatient)}
            </p>
          )}
        </section>

        <div className="grid gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(300px,0.8fr)]">
          <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
              <div>
                <h2 className="font-semibold text-slate-900">
                  MRI Preview
                </h2>
                <p className="mt-1 text-xs text-slate-500">
                  Citra asli digunakan sebagai referensi dan tidak dimodifikasi.
                </p>
              </div>
              {selectedMRI && (
                <span className="rounded-lg bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-600">
                  {getMRIName(selectedMRI)}
                </span>
              )}
            </div>

            <div className="flex min-h-[320px] items-center justify-center bg-slate-950 p-4">
              {loadingPreview ? (
                <div className="flex items-center gap-2 text-sm text-slate-300">
                  <LoaderCircle size={18} className="animate-spin" />
                  Memuat preview MRI...
                </div>
              ) : previewUrl ? (
                <img
                  src={previewUrl}
                  alt="MRI preview"
                  className="max-h-[560px] max-w-full object-contain"
                />
              ) : (
                <div className="px-6 text-center text-sm text-slate-400">
                  Pilih pasien dan MRI untuk menampilkan citra.
                </div>
              )}
            </div>

            {selectedMRI && (
              <div className="border-t border-slate-200 px-5 py-3 text-xs text-slate-500">
                File: {getMRIName(selectedMRI)}
                {typeof asRecord(selectedMRI).file_size === "number" && (
                  <>
                    {" · "}
                    Ukuran: {formatBytes(
                      Number(asRecord(selectedMRI).file_size),
                    )}
                  </>
                )}
              </div>
            )}
          </section>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center gap-2">
              <History size={19} className="text-emerald-700" />
              <h2 className="font-semibold text-slate-900">
                Refinement Target
              </h2>
            </div>

            {loadingHistory || loadingDetail ? (
              <div className="mt-8 flex items-center justify-center gap-2 py-8 text-sm text-slate-500">
                <LoaderCircle size={18} className="animate-spin" />
                Memuat hasil segmentasi...
              </div>
            ) : selectedDetail ? (
              <div className="mt-5 space-y-4">
                <div className="rounded-xl bg-slate-50 p-4">
                  <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                    Model
                  </p>
                  <p className="mt-1 font-semibold capitalize text-slate-900">
                    {selectedDetail.model_name.replaceAll("_", " ")}
                  </p>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div className="rounded-xl border border-slate-200 p-3">
                    <p className="text-xs text-slate-500">Result type</p>
                    <p className="mt-1 text-sm font-semibold capitalize text-slate-800">
                      {selectedDetail.result_type}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-200 p-3">
                    <p className="text-xs text-slate-500">Version</p>
                    <p className="mt-1 text-sm font-semibold text-slate-800">
                      {selectedDetail.version}
                    </p>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-200 p-3">
                  <p className="text-xs text-slate-500">Created</p>
                  <p className="mt-1 text-sm font-medium text-slate-800">
                    {selectedDetail.created_at
                      ? new Date(selectedDetail.created_at).toLocaleString(
                          "id-ID",
                        )
                      : "—"}
                  </p>
                </div>

                <div className="rounded-xl border border-slate-200 p-3">
                  <p className="text-xs text-slate-500">Mask status</p>
                  <p className="mt-1 text-sm font-semibold text-emerald-700">
                    {initialMask ? "Mask tersedia" : "Mask tidak tersedia"}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={handleOpenEditor}
                  disabled={!canOpenEditor || saving}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-700 px-4 py-3 text-sm font-semibold text-white transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <Wand2 size={17} />
                  Open Refinement Editor
                </button>

                <p className="text-xs leading-5 text-slate-500">
                  Editor memuat mask dari hasil yang dipilih. Jika hasil sumber adalah prediksi AI, penyimpanan membuat record anotasi manual terpisah agar prediksi asli tidak berubah. Jika sumber sudah manual, penyimpanan membuat versi anotasi berikutnya.
                </p>
                {mode === "polygon" && (
                  <button type="button" onClick={handleOpenBlankPolygon} disabled={!previewUrl || loadingPreview || saving} className="mt-3 inline-flex w-full items-center justify-center gap-2 rounded-xl border border-violet-200 bg-violet-50 px-4 py-3 text-sm font-semibold text-violet-800 hover:bg-violet-100 disabled:opacity-50">
                    Buat polygon baru dari MRI asli
                  </button>
                )}
              </div>
            ) : (
              <div className="mt-6 rounded-xl border border-dashed border-slate-300 px-4 py-10 text-center">
                <History
                  size={28}
                  className="mx-auto text-slate-300"
                />
                <p className="mt-3 text-sm font-medium text-slate-700">
                  Belum ada hasil segmentasi terpilih
                </p>
                <p className="mt-1 text-xs leading-5 text-slate-500">
                  {mode === "polygon"
                    ? "Kamu dapat langsung menggambar polygon baru di atas MRI tanpa menunggu data polygon atau hasil AI."
                    : "Pilih MRI yang memiliki hasil inference atau anotasi tersimpan, kemudian pilih hasilnya pada daftar Segmentation Result."}
                </p>
                {mode === "polygon" && (
                  <button type="button" onClick={handleOpenBlankPolygon} disabled={!previewUrl || loadingPreview || saving} className="mt-4 inline-flex items-center justify-center gap-2 rounded-xl bg-violet-700 px-4 py-3 text-sm font-semibold text-white hover:bg-violet-800 disabled:opacity-50">
                    Gambar polygon baru
                  </button>
                )}
              </div>
            )}
          </section>
        </div>

        <section className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
          <div className="flex items-start gap-3">
            <AlertCircle
              size={18}
              className="mt-0.5 shrink-0 text-amber-700"
            />
            <div>
              <h2 className="text-sm font-semibold text-amber-900">
                Research notice
              </h2>
              <p className="mt-1 text-xs leading-5 text-amber-800">
                Fitur ini ditujukan untuk penelitian dan penyuntingan mask
                segmentasi. Hasil segmentasi AI maupun hasil refinement bukan
                diagnosis medis dan tidak boleh menjadi satu-satunya dasar
                keputusan klinis.
              </p>
            </div>
          </div>
        </section>
      </div>

      {editorOpen && previewUrl && (
        <div className="fixed inset-0 z-50 overflow-y-auto bg-slate-950/85 p-3 md:p-6">
          <div className="mx-auto my-4 max-w-7xl rounded-2xl bg-white p-4 shadow-2xl md:p-6">
            <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-emerald-700">
                  {mode === "polygon" ? "Interactive Polygon Editing" : "Interactive Mask Refinement"}
                </p>
                <h2 className="mt-1 text-xl font-bold text-slate-900">
                  {editorTitle}
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  {selectedMRI ? getMRIName(selectedMRI) : "MRI"}
                </p>
              </div>

              <button
                type="button"
                onClick={handleCloseEditor}
                disabled={saving}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50"
              >
                Tutup editor
              </button>
            </div>

            <SegmentationEditor
              imageUrl={previewUrl}
              initialMaskBase64={initialMask}
              title={editorTitle}
              onSave={handleSaveRefinement}
              onClose={handleCloseEditor}
              initialTool={mode === "polygon" ? "polygon" : "brush"}
              maskSchema={
                mode === "refinement" &&
                (
                  selectedDetail?.model_name === "attention_unet" ||
                  selectedDetail?.parameters?.label_schema === "binary_foreground" ||
                  selectedDetail?.parameters?.source_model_name === "attention_unet"
                )
                  ? "binary_foreground"
                  : "semantic"
              }
            />

            {saving && (
              <div className="mt-4 flex items-center justify-center gap-2 rounded-xl bg-emerald-50 p-3 text-sm font-medium text-emerald-800">
                <LoaderCircle size={17} className="animate-spin" />
                Menyimpan hasil refinement...
              </div>
            )}
          </div>
        </div>
      )}
    </main>
  );
}
