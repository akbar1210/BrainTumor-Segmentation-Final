import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import type { ReactNode } from "react";

import {
  Activity,
  Brain,
  ChevronLeft,
  ChevronRight,
  FileImage,
  Filter,
  History,
  LoaderCircle,
  RefreshCw,
  Search,
  Trash2,
  UserRound,
  X,
} from "lucide-react";

import { useAuth } from "../context/AuthContext";

import {
  getPatients,
  getPatientMRI,
  getMRIImageBlob,
  getSegmentationHistory,
  getSegmentationDetail,
  deleteSegmentationResult,
} from "../services/segmentationApi";

type AnyRecord = Record<string, any>;

type HistoryRow = {
  id: string;
  imageId: string;
  patientId: string;
  patientName: string;
  imageName: string;
  modelName: string;
  resultType: string;
  version: number;
  createdAt: string | null;
  inferenceTime: number | null;
  confidence: number | null;
  original: AnyRecord;
};

type FilterModel =
  | "all"
  | "attention_unet"
  | "yolo11_seg"
  | "manual"
  | "combined";

type FilterType =
  | "all"
  | "prediction"
  | "manual"
  | "edited";

const MODEL_LABELS: Record<string, string> = {
  attention_unet: "Attention U-Net",
  yolo11_seg: "YOLO11-Seg",
  manual: "Manual Annotation",
  combined: "Combined",
};

const TYPE_LABELS: Record<string, string> = {
  prediction: "AI Prediction",
  manual: "Manual Annotation",
  edited: "Edited Annotation",
};

const CLASS_LABELS: Record<string, string> = {
  "0": "Background",
  "1": "Glioma",
  "2": "Meningioma",
  "3": "Pituitary",
};

function unwrap(value: any): any {
  if (
    value &&
    typeof value === "object" &&
    "data" in value
  ) {
    return value.data;
  }

  return value;
}

function toArray(value: any): AnyRecord[] {
  const result = unwrap(value);

  if (Array.isArray(result)) {
    return result;
  }

  if (!result || typeof result !== "object") {
    return [];
  }

  if (Array.isArray(result.items)) return result.items;
  if (Array.isArray(result.results)) return result.results;
  if (Array.isArray(result.patients)) return result.patients;
  if (Array.isArray(result.images)) return result.images;
  if (Array.isArray(result.history)) return result.history;

  if (Array.isArray(result.data)) return result.data;
  if (Array.isArray(result.data?.items)) return result.data.items;
  if (Array.isArray(result.data?.results)) return result.data.results;

  return [];
}

function getId(value: AnyRecord): string {
  return String(
    value?.id ??
    value?.uuid ??
    value?.patient_id ??
    value?.image_id ??
    value?.result_id ??
    "",
  );
}

function getPatientName(patient: AnyRecord): string {
  const fullName = [
    patient?.first_name,
    patient?.middle_name,
    patient?.last_name,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    patient?.full_name ||
    patient?.name ||
    fullName ||
    patient?.patient_code ||
    "Unknown Patient"
  );
}

function getImageName(image: AnyRecord): string {
  return (
    image?.file_name ||
    image?.original_filename ||
    image?.filename ||
    image?.name ||
    `MRI ${image?.slice_number ?? ""}`.trim()
  );
}

function getErrorMessage(error: unknown): string {
  const value = error as AnyRecord;

  const detail =
    value?.response?.data?.detail ??
    value?.response?.data?.message ??
    value?.message;

  if (Array.isArray(detail)) {
    return detail
      .map((item: AnyRecord) => item?.msg ?? String(item))
      .join(", ");
  }

  return String(detail || "An unexpected error occurred.");
}

function formatDate(value: string | null): string {
  if (!value) return "—";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "—";
  }

  return new Intl.DateTimeFormat("id-ID", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function formatDuration(value: number | null): string {
  if (value === null || !Number.isFinite(value)) {
    return "—";
  }

  return `${value.toFixed(2)} ms`;
}

function formatConfidence(value: number | null): string {
  if (value === null || !Number.isFinite(value)) {
    return "—";
  }

  const percentage = value <= 1 ? value * 100 : value;

  return `${percentage.toFixed(1)}%`;
}

function getModelLabel(model: string): string {
  return MODEL_LABELS[model] || model || "Unknown Model";
}

function getTypeLabel(type: string): string {
  return TYPE_LABELS[type] || type || "Unknown";
}

function getMaskSource(
  detail: AnyRecord | null,
): string | null {
  if (!detail) return null;

  const candidates = [
    detail?.semantic_mask_png_base64,
    detail?.mask_png_base64,
    detail?.mask_base64,
    detail?.semantic_mask_base64,
    detail?.mask?.data,
    detail?.mask?.base64,
  ];

  const source = candidates.find(
    (item) =>
      typeof item === "string" &&
      item.length > 0,
  );

  if (!source) return null;

  if (source.startsWith("data:image/")) {
    return source;
  }

  return `data:image/png;base64,${source}`;
}

function getDetailPayload(value: any): AnyRecord {
  const result = unwrap(value);

  if (
    result?.result &&
    typeof result.result === "object"
  ) {
    return result.result;
  }

  if (
    result?.data &&
    typeof result.data === "object" &&
    !Array.isArray(result.data)
  ) {
    return result.data;
  }

  return result || {};
}

function getRoleName(
  user: AnyRecord | null,
): string {
  return String(
    user?.role ??
    user?.user?.role ??
    "",
  ).toLowerCase();
}

function getRoleBadge(role: string): string {
  const labels: Record<string, string> = {
    admin: "Administrator",
    researcher: "Researcher",
    examiner: "Examiner",
    annotator: "Annotator",
    viewer: "Viewer",
  };

  return labels[role] || role || "User";
}

export default function SegmentationHistoryPage() {
  const auth = useAuth() as unknown as AnyRecord;

  const user = (auth?.user ?? null) as AnyRecord | null;
  const role = getRoleName(user);

  const [history, setHistory] = useState<HistoryRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const [search, setSearch] = useState("");

  const [modelFilter, setModelFilter] =
    useState<FilterModel>("all");

  const [typeFilter, setTypeFilter] =
    useState<FilterType>("all");

  const [selectedRecord, setSelectedRecord] =
    useState<HistoryRow | null>(null);

  const [detail, setDetail] =
    useState<AnyRecord | null>(null);

  const [detailLoading, setDetailLoading] =
    useState(false);

  const [detailError, setDetailError] =
    useState("");
  const [detailMRIUrl, setDetailMRIUrl] = useState<string | null>(null);
  const [detailMRIError, setDetailMRIError] = useState("");
  const [showOverlay, setShowOverlay] = useState(true);
  const [overlayOpacity, setOverlayOpacity] = useState(0.55);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deleteMessage, setDeleteMessage] = useState("");

  const canDeleteRecords = role === "admin" || role === "researcher" || role === "examiner";

  const [page, setPage] = useState(1);

  const pageSize = 10;

  const loadHistory = useCallback(
    async (isRefresh = false) => {
      if (isRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }

      setError("");

      try {
        const patientResponse = await getPatients();
        const patients = toArray(patientResponse);

        const patientTasks = patients.map(
          async (patient) => {
            const patientId = getId(patient);

            if (!patientId) return [];

            try {
              const mriResponse =
                await getPatientMRI(patientId);

              const images = toArray(mriResponse);

              const imageTasks = images.map(
                async (image) => {
                  const imageId = getId(image);

                  if (!imageId) return [];

                  try {
                    const historyResponse =
                      await getSegmentationHistory(imageId);

                    const records = toArray(historyResponse);

                    return records.map(
                      (record): HistoryRow => ({
                        id: getId(record),
                        imageId,
                        patientId,
                        patientName: getPatientName(patient),
                        imageName: getImageName(image),

                        modelName: String(
                          record?.model_name ??
                          record?.model ??
                          "unknown",
                        ),

                        resultType: String(
                          record?.result_type ??
                          record?.type ??
                          "unknown",
                        ),

                        version: Number(
                          record?.version ?? 1,
                        ),

                        createdAt:
                          record?.created_at ??
                          record?.updated_at ??
                          record?.timestamp ??
                          null,

                        inferenceTime:
                          record?.inference_time_ms != null
                            ? Number(record.inference_time_ms)
                            : record?.inference_time != null
                              ? Number(record.inference_time)
                              : null,

                        confidence:
                          record?.confidence != null
                            ? Number(record.confidence)
                            : null,

                        original: record,
                      }),
                    );
                  } catch {
                    // Kegagalan satu MRI tidak menghentikan
                    // pemuatan riwayat MRI lainnya.
                    return [];
                  }
                },
              );

              const imageResults =
                await Promise.all(imageTasks);

              return imageResults.flat();
            } catch {
              return [];
            }
          },
        );

        const patientResults =
          await Promise.all(patientTasks);

        const rows: HistoryRow[] =
          patientResults.flat();

        rows.sort((a, b) => {
          const dateA = a.createdAt
            ? new Date(a.createdAt).getTime()
            : 0;

          const dateB = b.createdAt
            ? new Date(b.createdAt).getTime()
            : 0;

          return dateB - dateA;
        });

        setHistory(rows);
      } catch (loadError) {
        setError(getErrorMessage(loadError));
        setHistory([]);
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [],
  );

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  const filteredHistory = useMemo(() => {
    const normalizedSearch =
      search.trim().toLowerCase();

    return history.filter((record) => {
      const matchesSearch =
        !normalizedSearch ||
        [
          record.patientName,
          record.imageName,
          record.modelName,
          record.resultType,
          record.id,
        ]
          .join(" ")
          .toLowerCase()
          .includes(normalizedSearch);

      const matchesModel =
        modelFilter === "all" ||
        record.modelName === modelFilter;

      const matchesType =
        typeFilter === "all" ||
        record.resultType === typeFilter;

      return (
        matchesSearch &&
        matchesModel &&
        matchesType
      );
    });
  }, [
    history,
    search,
    modelFilter,
    typeFilter,
  ]);

  const totalPages = Math.max(
    1,
    Math.ceil(filteredHistory.length / pageSize),
  );

  const visibleHistory = useMemo(() => {
    const start = (page - 1) * pageSize;

    return filteredHistory.slice(
      start,
      start + pageSize,
    );
  }, [filteredHistory, page]);

  useEffect(() => {
    setPage(1);
  }, [search, modelFilter, typeFilter]);

  const statistics = useMemo(() => {
    return {
      total: history.length,

      predictions: history.filter(
        (item) => item.resultType === "prediction",
      ).length,

      manual: history.filter(
        (item) =>
          item.resultType === "manual" ||
          item.resultType === "edited",
      ).length,

      attention: history.filter(
        (item) =>
          item.modelName === "attention_unet",
      ).length,

      yolo: history.filter(
        (item) =>
          item.modelName === "yolo11_seg",
      ).length,
    };
  }, [history]);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    setDetailMRIUrl(null);
    setDetailMRIError("");
    if (!selectedRecord?.imageId) return;

    void getMRIImageBlob(selectedRecord.imageId)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setDetailMRIUrl(objectUrl);
      })
      .catch((error) => {
        if (!active) return;
        setDetailMRIError(getErrorMessage(error));
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [selectedRecord?.imageId]);

  const handleOpenDetail = async (
    record: HistoryRow,
  ) => {
    setSelectedRecord(record);
    setDetail(null);
    setDetailError("");
    setDetailLoading(true);

    try {
      const response =
        await getSegmentationDetail(record.id);

      setDetail(getDetailPayload(response));
    } catch (detailLoadError) {
      setDetailError(
        getErrorMessage(detailLoadError),
      );
    } finally {
      setDetailLoading(false);
    }
  };

  const handleCloseDetail = () => {
    setSelectedRecord(null);
    setDetail(null);
    setDetailError("");
    setDetailLoading(false);
  };

  const handleDeleteRecord = async (record: HistoryRow) => {
    if (!canDeleteRecords || deletingId) return;

    const confirmed = window.confirm(
      `Hapus hasil segmentasi ini? Semua file mask dari seluruh versinya akan ikut dihapus. Snapshot evaluasi akan tetap dipertahankan.`,
    );
    if (!confirmed) return;

    setDeletingId(record.id);
    setDeleteMessage("");
    setError("");

    try {
      const response = await deleteSegmentationResult(record.id);
      setHistory((current) => current.filter((item) => item.id !== record.id));
      if (selectedRecord?.id === record.id) {
        handleCloseDetail();
      }
      setDeleteMessage(
        response.storage_cleanup_warning
          ? "Data segmentasi terhapus, tetapi ada file mask yang perlu dibersihkan manual."
          : "Hasil segmentasi dan file mask versinya berhasil dihapus.",
      );
    } catch (deleteError) {
      setError(getErrorMessage(deleteError));
    } finally {
      setDeletingId(null);
    }
  };

  const maskSource = getMaskSource(detail);

  const detailModel =
    detail?.model_name ??
    selectedRecord?.modelName ??
    "unknown";

  const detailType =
    detail?.result_type ??
    selectedRecord?.resultType ??
    "unknown";

  const detailVersion =
    detail?.version ??
    selectedRecord?.version ??
    1;

  const detailInferenceTime =
    detail?.inference_time_ms ??
    detail?.inference_time ??
    selectedRecord?.inferenceTime ??
    null;

  const detailConfidence =
    detail?.confidence ??
    selectedRecord?.confidence ??
    null;

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="mb-2 flex items-center gap-2 text-sm text-slate-500">
            <History size={16} />
            <span>AI Analysis</span>
            <ChevronRight size={14} />
            <span className="text-slate-700">
              Segmentation History
            </span>
          </div>

          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Segmentation History
          </h1>

          <p className="mt-1 text-sm text-slate-500">
            Browse and review saved MRI segmentation and inference results.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="hidden rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-600 sm:block">
            <UserRound
              className="mr-2 inline-block"
              size={15}
            />
            {getRoleBadge(role)}
          </div>

          <button
            type="button"
            onClick={() => void loadHistory(true)}
            disabled={loading || refreshing}
            className="inline-flex items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 shadow-sm transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshCw
              size={16}
              className={
                refreshing ? "animate-spin" : ""
              }
            />
            Refresh
          </button>
        </div>
      </div>

      {/* Error */}
      {error && (
        <div className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          <Activity
            size={18}
            className="mt-0.5 shrink-0"
          />

          <div>
            <p className="font-semibold">
              Unable to load segmentation history
            </p>

            <p className="mt-1">{error}</p>
          </div>
        </div>
      )}

      {deleteMessage && (
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm text-slate-700">
          {deleteMessage}
        </div>
      )}

      {/* Statistics */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total Results"
          value={statistics.total}
          icon={<History size={20} />}
          description="All saved segmentation records"
        />

        <StatCard
          label="AI Predictions"
          value={statistics.predictions}
          icon={<Brain size={20} />}
          description="Saved model predictions"
        />

        <StatCard
          label="Manual & Edited"
          value={statistics.manual}
          icon={<FileImage size={20} />}
          description="Annotation and refinement records"
        />

        <StatCard
          label="Model Results"
          value={
            statistics.attention +
            statistics.yolo
          }
          icon={<Activity size={20} />}
          description={`Attention U-Net: ${statistics.attention} · YOLO11: ${statistics.yolo}`}
        />
      </div>

      {/* History Table */}
      <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-200 p-4 sm:p-5">
          <div className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between">
            <div>
              <h2 className="font-semibold text-slate-900">
                Segmentation Records
              </h2>

              <p className="mt-1 text-sm text-slate-500">
                Search and filter previously saved results.
              </p>
            </div>

            {/* Search and Filters */}
            <div className="flex flex-col gap-3 sm:flex-row">
              <div className="relative min-w-0 sm:w-64">
                <Search
                  size={17}
                  className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
                />

                <input
                  type="text"
                  value={search}
                  onChange={(event) =>
                    setSearch(event.target.value)
                  }
                  placeholder="Search patient, MRI, model..."
                  className="w-full rounded-lg border border-slate-200 py-2.5 pl-9 pr-3 text-sm outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                />
              </div>

              <div className="relative">
                <Filter
                  size={15}
                  className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
                />

                <select
                  value={modelFilter}
                  onChange={(event) =>
                    setModelFilter(
                      event.target.value as FilterModel,
                    )
                  }
                  className="w-full appearance-none rounded-lg border border-slate-200 bg-white py-2.5 pl-9 pr-8 text-sm outline-none focus:border-blue-500 sm:w-48"
                >
                  <option value="all">All Models</option>
                  <option value="attention_unet">
                    Attention U-Net
                  </option>
                  <option value="yolo11_seg">
                    YOLO11-Seg
                  </option>
                  <option value="manual">Manual</option>
                  <option value="combined">Combined</option>
                </select>
              </div>

              <select
                value={typeFilter}
                onChange={(event) =>
                  setTypeFilter(
                    event.target.value as FilterType,
                  )
                }
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm outline-none focus:border-blue-500 sm:w-44"
              >
                <option value="all">
                  All Result Types
                </option>
                <option value="prediction">
                  AI Prediction
                </option>
                <option value="manual">Manual</option>
                <option value="edited">Edited</option>
              </select>
            </div>
          </div>
        </div>

        {/* Loading */}
        {loading ? (
          <div className="flex min-h-64 flex-col items-center justify-center gap-3 text-slate-500">
            <LoaderCircle
              size={28}
              className="animate-spin text-blue-600"
            />

            <p className="text-sm">
              Loading segmentation history...
            </p>
          </div>
        ) : visibleHistory.length === 0 ? (
          /* Empty State */
          <div className="flex min-h-64 flex-col items-center justify-center px-6 text-center">
            <div className="mb-3 rounded-full bg-slate-100 p-4">
              <History
                size={26}
                className="text-slate-400"
              />
            </div>

            <h3 className="font-semibold text-slate-800">
              No segmentation records found
            </h3>

            <p className="mt-1 max-w-md text-sm text-slate-500">
              {history.length === 0
                ? "Saved segmentation and inference results will appear here."
                : "Try changing your search term or filters."}
            </p>

            {(search ||
              modelFilter !== "all" ||
              typeFilter !== "all") && (
              <button
                type="button"
                onClick={() => {
                  setSearch("");
                  setModelFilter("all");
                  setTypeFilter("all");
                }}
                className="mt-4 text-sm font-medium text-blue-600 hover:text-blue-700"
              >
                Clear filters
              </button>
            )}
          </div>
        ) : (
          <>
            {/* Records */}
            <div className="overflow-x-auto">
              <table className="w-full min-w-[850px] text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-5 py-3 font-semibold">
                      Patient / MRI
                    </th>

                    <th className="px-5 py-3 font-semibold">
                      Model
                    </th>

                    <th className="px-5 py-3 font-semibold">
                      Result Type
                    </th>

                    <th className="px-5 py-3 font-semibold">
                      Version
                    </th>

                    <th className="px-5 py-3 font-semibold">
                      Created At
                    </th>

                    <th className="px-5 py-3 text-right font-semibold">
                      Action
                    </th>
                  </tr>
                </thead>

                <tbody className="divide-y divide-slate-100">
                  {visibleHistory.map((record) => (
                    <tr
                      key={`${record.id}-${record.imageId}`}
                      className="transition hover:bg-slate-50"
                    >
                      <td className="px-5 py-4">
                        <p className="font-medium text-slate-900">
                          {record.patientName}
                        </p>

                        <p className="mt-1 text-xs text-slate-500">
                          {record.imageName}
                        </p>
                      </td>

                      <td className="px-5 py-4">
                        <span className="inline-flex rounded-full bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700">
                          {getModelLabel(record.modelName)}
                        </span>
                      </td>

                      <td className="px-5 py-4">
                        <span
                          className={`inline-flex rounded-full px-2.5 py-1 text-xs font-medium ${
                            record.resultType === "prediction"
                              ? "bg-violet-50 text-violet-700"
                              : record.resultType === "edited"
                                ? "bg-amber-50 text-amber-700"
                                : "bg-emerald-50 text-emerald-700"
                          }`}
                        >
                          {getTypeLabel(record.resultType)}
                        </span>
                      </td>

                      <td className="px-5 py-4 text-slate-600">
                        v{record.version}
                      </td>

                      <td className="px-5 py-4 text-slate-600">
                        {formatDate(record.createdAt)}
                      </td>

                      <td className="px-5 py-4 text-right">
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => void handleOpenDetail(record)}
                            className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 transition hover:border-blue-200 hover:bg-blue-50 hover:text-blue-700"
                          >
                            View Details
                          </button>
                          {canDeleteRecords && (
                            <button
                              type="button"
                              onClick={() => void handleDeleteRecord(record)}
                              disabled={deletingId !== null}
                              title="Delete segmentation and all mask versions"
                              aria-label={`Delete segmentation ${record.id}`}
                              className="inline-flex items-center justify-center rounded-lg border border-red-200 p-2 text-red-600 transition hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-50"
                            >
                              {deletingId === record.id ? (
                                <LoaderCircle size={15} className="animate-spin" />
                              ) : (
                                <Trash2 size={15} />
                              )}
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination */}
            <div className="flex flex-col gap-3 border-t border-slate-200 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-sm text-slate-500">
                Showing{" "}
                <span className="font-medium text-slate-700">
                  {(page - 1) * pageSize + 1}
                </span>
                {"–"}
                <span className="font-medium text-slate-700">
                  {Math.min(
                    page * pageSize,
                    filteredHistory.length,
                  )}
                </span>{" "}
                of{" "}
                <span className="font-medium text-slate-700">
                  {filteredHistory.length}
                </span>{" "}
                records
              </p>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() =>
                    setPage((current) =>
                      Math.max(1, current - 1),
                    )
                  }
                  disabled={page <= 1}
                  className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                  aria-label="Previous page"
                >
                  <ChevronLeft size={17} />
                </button>

                <span className="min-w-20 text-center text-sm text-slate-600">
                  Page {page} of {totalPages}
                </span>

                <button
                  type="button"
                  onClick={() =>
                    setPage((current) =>
                      Math.min(totalPages, current + 1),
                    )
                  }
                  disabled={page >= totalPages}
                  className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                  aria-label="Next page"
                >
                  <ChevronRight size={17} />
                </button>
              </div>
            </div>
          </>
        )}
      </section>

      {/* Detail Modal */}
      {selectedRecord && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-3 sm:p-6">
          <div className="flex max-h-[92vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
            {/* Modal Header */}
            <div className="flex items-start justify-between border-b border-slate-200 px-5 py-4 sm:px-6">
              <div>
                <h2 className="text-lg font-bold text-slate-900">
                  Segmentation Result Details
                </h2>

                <p className="mt-1 text-xs text-slate-500">
                  Record ID: {selectedRecord.id}
                </p>
              </div>

              <button
                type="button"
                onClick={handleCloseDetail}
                className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                aria-label="Close details"
              >
                <X size={20} />
              </button>
            </div>

            {/* Modal Content */}
            <div className="overflow-y-auto p-5 sm:p-6">
              {detailLoading ? (
                <div className="flex min-h-56 flex-col items-center justify-center gap-3 text-slate-500">
                  <LoaderCircle
                    size={28}
                    className="animate-spin text-blue-600"
                  />

                  <p className="text-sm">
                    Loading result details...
                  </p>
                </div>
              ) : detailError ? (
                <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
                  {detailError}
                </div>
              ) : detail ? (
                <div className="space-y-6">
                  {/* Metadata */}
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    <DetailItem
                      label="Patient"
                      value={selectedRecord.patientName}
                    />

                    <DetailItem
                      label="MRI Image"
                      value={selectedRecord.imageName}
                    />

                    <DetailItem
                      label="Model"
                      value={getModelLabel(detailModel)}
                    />

                    <DetailItem
                      label="Result Type"
                      value={getTypeLabel(detailType)}
                    />

                    <DetailItem
                      label="Version"
                      value={`v${detailVersion}`}
                    />

                    <DetailItem
                      label="Created At"
                      value={formatDate(
                        detail?.created_at ??
                        selectedRecord.createdAt,
                      )}
                    />

                    <DetailItem
                      label="Inference Time"
                      value={formatDuration(
                        detailInferenceTime == null
                          ? null
                          : Number(detailInferenceTime),
                      )}
                    />

                    <DetailItem
                      label="Confidence"
                      value={formatConfidence(
                        detailConfidence == null
                          ? null
                          : Number(detailConfidence),
                      )}
                    />

                    <DetailItem
                      label="Created By"
                      value={
                        detail?.created_by?.full_name ||
                        detail?.created_by?.email ||
                        detail?.created_by_name ||
                        detail?.created_by_id ||
                        "—"
                      }
                    />
                  </div>

                  {/* MRI source and saved mask overlay */}
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <h3 className="flex items-center gap-2 font-semibold text-slate-900">
                        <FileImage size={18} /> MRI source & saved overlay
                      </h3>
                      <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-600">
                        <input type="checkbox" checked={showOverlay} onChange={(event) => setShowOverlay(event.target.checked)} />
                        Show mask overlay
                      </label>
                    </div>
                    <div className="grid gap-4 lg:grid-cols-2">
                      <div>
                        <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Original MRI</p>
                        <div className="flex min-h-56 items-center justify-center rounded-xl border border-slate-200 bg-slate-950 p-3">
                          {detailMRIUrl ? <img src={detailMRIUrl} alt="Original MRI source" className="max-h-[420px] max-w-full object-contain" /> : <p className="text-xs text-slate-400">{detailMRIError || "Loading MRI source…"}</p>}
                        </div>
                      </div>
                      <div>
                        <div className="mb-2 flex items-center justify-between gap-2">
                          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">MRI + mask overlay</p>
                          <label className="flex items-center gap-2 text-xs text-slate-500">Opacity <input aria-label="Overlay opacity" type="range" min="0.1" max="1" step="0.05" value={overlayOpacity} onChange={(event) => setOverlayOpacity(Number(event.target.value))} /></label>
                        </div>
                        <div className="relative flex min-h-56 items-center justify-center overflow-hidden rounded-xl border border-slate-200 bg-slate-950 p-3">
                          {detailMRIUrl ? <img src={detailMRIUrl} alt="MRI with segmentation overlay" className="max-h-[420px] max-w-full object-contain" /> : null}
                          {showOverlay && maskSource && <img src={maskSource} alt="Segmentation overlay mask" className="absolute inset-3 m-auto max-h-[calc(100%-1.5rem)] max-w-[calc(100%-1.5rem)] object-contain" style={{ opacity: overlayOpacity, mixBlendMode: "screen" }} />}
                          {!detailMRIUrl && <p className="text-xs text-slate-400">MRI source unavailable</p>}
                          {detailMRIUrl && !maskSource && <p className="absolute bottom-3 rounded bg-slate-900/80 px-2 py-1 text-xs text-white">Mask preview unavailable</p>}
                        </div>
                      </div>
                    </div>
                    <div>
                      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Saved semantic mask</p>
                      {maskSource ? <div className="flex min-h-40 items-center justify-center rounded-xl border border-slate-200 bg-slate-950 p-3"><img src={maskSource} alt="Saved segmentation mask" className="max-h-[320px] max-w-full object-contain" /></div> : <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-5 text-sm text-slate-500">Mask preview tidak tersedia atau file mask tidak dapat dibaca.</div>}
                    </div>
                  </div>

                  {/* Class Mapping */}
                  <div>
                    <h3 className="mb-3 font-semibold text-slate-900">
                      Class Mapping
                    </h3>

                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      {Object.entries(
                        detail?.class_mapping ||
                        CLASS_LABELS,
                      ).map(([classId, className]) => (
                        <div
                          key={classId}
                          className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2"
                        >
                          <p className="text-xs text-slate-500">
                            Class {classId}
                          </p>

                          <p className="mt-1 text-sm font-medium text-slate-800">
                            {String(className)}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Parameters */}
                  {detail?.parameters && (
                    <div>
                      <h3 className="mb-3 font-semibold text-slate-900">
                        Inference / Refinement Parameters
                      </h3>

                      <pre className="overflow-x-auto rounded-xl bg-slate-950 p-4 text-xs leading-6 text-slate-100">
                        {JSON.stringify(
                          detail.parameters,
                          null,
                          2,
                        )}
                      </pre>
                    </div>
                  )}
                </div>
              ) : (
                <div className="py-12 text-center text-sm text-slate-500">
                  No detail data available.
                </div>
              )}
            </div>

            {/* Modal Footer */}
            <div className="flex justify-end border-t border-slate-200 px-5 py-4">
              <button
                type="button"
                onClick={handleCloseDetail}
                className="rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

/* Statistics Card */
function StatCard({
  label,
  value,
  icon,
  description,
}: {
  label: string;
  value: number;
  icon: ReactNode;
  description: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-sm font-medium text-slate-500">
            {label}
          </p>

          <p className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
            {value.toLocaleString("id-ID")}
          </p>
        </div>

        <div className="rounded-lg bg-blue-50 p-2.5 text-blue-600">
          {icon}
        </div>
      </div>

      <p className="mt-3 text-xs text-slate-500">
        {description}
      </p>
    </div>
  );
}

/* Detail Information Item */
function DetailItem({
  label,
  value,
}: {
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
      <p className="text-xs font-medium text-slate-500">
        {label}
      </p>

      <p className="mt-1 break-words text-sm font-semibold text-slate-800">
        {value || "—"}
      </p>
    </div>
  );
}
