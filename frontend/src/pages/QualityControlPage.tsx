
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import {
  AlertCircle,
  Check,
  CheckCircle2,
  Clock3,
  Eye,
  History,
  LoaderCircle,
  RefreshCw,
  Search,
  ShieldCheck,
  X,
  XCircle,
} from "lucide-react";

import { useAuth } from "../context/AuthContext";

import {
  getMRIImageBlob,
  getSegmentationDetail,
} from "../services/segmentationApi";

import {
  getQualityReviewDetail,
  getQualityReviewSummary,
  getQualityReviews,
  submitQualityDecision,
} from "../services/qualityControlApi";

import type {
  QualityReviewDetail,
  QualityReviewQueueItem,
  QualityReviewStatus,
  QualityReviewSummary,
} from "../types/qualityControl";

import type {
  SegmentationDetail,
} from "../types/segmentationStorage";


type StatusFilter = QualityReviewStatus | "all";


const EMPTY_SUMMARY: QualityReviewSummary = {
  total: 0,
  pending: 0,
  approved: 0,
  rejected: 0,
};


function formatDate(value: string | null | undefined) {
  if (!value) {
    return "—";
  }

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "—";
  }

  return new Intl.DateTimeFormat("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}


function getStatusLabel(status: QualityReviewStatus) {
  switch (status) {
    case "approved":
      return "Approved";

    case "rejected":
      return "Rejected";

    default:
      return "Pending";
  }
}


function StatusBadge({
  status,
}: {
  status: QualityReviewStatus;
}) {
  const styles: Record<QualityReviewStatus, string> = {
    pending: "bg-amber-50 text-amber-700 border-amber-200",
    approved: "bg-emerald-50 text-emerald-700 border-emerald-200",
    rejected: "bg-rose-50 text-rose-700 border-rose-200",
  };

  return (
    <span
      className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold ${styles[status]}`}
    >
      {getStatusLabel(status)}
    </span>
  );
}


function SummaryCard({
  label,
  value,
  description,
  icon: Icon,
}: {
  label: string;
  value: number;
  description: string;
  icon: typeof ShieldCheck;
}) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-medium text-slate-500">
            {label}
          </p>

          <p className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
            {value}
          </p>

          <p className="mt-1 text-xs text-slate-500">
            {description}
          </p>
        </div>

        <div className="rounded-xl bg-slate-100 p-3 text-slate-600">
          <Icon size={21} />
        </div>
      </div>
    </div>
  );
}


export default function QualityControlPage() {
  const { user } = useAuth();

  const canReview =
    user?.role === "admin" ||
    (user?.role === "researcher" || user?.role === "examiner");

  const [items, setItems] = useState<QualityReviewQueueItem[]>([]);
  const [summary, setSummary] =
    useState<QualityReviewSummary>(EMPTY_SUMMARY);

  const [filter, setFilter] =
    useState<StatusFilter>("pending");

  const [search, setSearch] = useState("");

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const [selected, setSelected] =
    useState<QualityReviewQueueItem | null>(null);

  const [reviewDetail, setReviewDetail] =
    useState<QualityReviewDetail | null>(null);

  const [segmentationDetail, setSegmentationDetail] =
    useState<SegmentationDetail | null>(null);

  const [mriPreview, setMriPreview] = useState("");

  const [detailLoading, setDetailLoading] = useState(false);
  const [decisionLoading, setDecisionLoading] = useState(false);

  const [reviewNotes, setReviewNotes] = useState("");
  const [actionError, setActionError] = useState("");

  const [actionSuccess, setActionSuccess] = useState("");

  // Mencegah respons request lama menimpa detail terbaru.
  const detailRequestId = useRef(0);

  // Mencegah respons pencarian lama menimpa antrean terbaru.
  const queueRequestId = useRef(0);


  const loadData = useCallback(
    async (showRefresh = false) => {
      const requestId = ++queueRequestId.current;

      if (showRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }

      setError("");

      try {
        const [queue, stats] = await Promise.all([
          getQualityReviews("all", search),
          getQualityReviewSummary(),
        ]);

        if (requestId !== queueRequestId.current) {
          return;
        }

        setItems(queue);
        setSummary(stats);
      } catch (requestError) {
        if (requestId !== queueRequestId.current) {
          return;
        }

        console.error(
          "Quality Control loading error:",
          requestError,
        );

        setError(
          "Data Quality Control gagal dimuat. Periksa koneksi backend dan hak akses akun.",
        );
      } finally {
        if (requestId === queueRequestId.current) {
          setLoading(false);
          setRefreshing(false);
        }
      }
    },
    [search],
  );


  useEffect(() => {
    void loadData();

    return () => {
      queueRequestId.current += 1;
    };
  }, [loadData]);


  const filteredItems = useMemo(() => {
    if (filter === "all") {
      return items;
    }

    return items.filter(
      (item) => item.status === filter,
    );
  }, [items, filter]);


  const openReview = async (
    item: QualityReviewQueueItem,
  ) => {
    const requestId = ++detailRequestId.current;

    setSelected(item);
    setDetailLoading(true);
    setActionError("");
    setActionSuccess("");
    setReviewNotes("");

    setReviewDetail(null);
    setSegmentationDetail(null);
    setMriPreview("");

    try {
      const [
        review,
        segmentation,
        imageBlob,
      ] = await Promise.all([
        getQualityReviewDetail(item.result_id),
        getSegmentationDetail(item.result_id),
        getMRIImageBlob(item.image_id),
      ]);

      const previewUrl = URL.createObjectURL(imageBlob);

      if (requestId !== detailRequestId.current) {
        URL.revokeObjectURL(previewUrl);
        return;
      }

      setReviewDetail(review);
      setSegmentationDetail(segmentation);
      setMriPreview(previewUrl);

      setReviewNotes(
        review.reviewer_notes ?? "",
      );
    } catch (requestError) {
      if (requestId !== detailRequestId.current) {
        return;
      }

      console.error(
        "Review detail loading error:",
        requestError,
      );

      setActionError(
        "Detail hasil segmentasi gagal dimuat. Periksa akses MRI dan data segmentasi.",
      );
    } finally {
      if (requestId === detailRequestId.current) {
        setDetailLoading(false);
      }
    }
  };


  const closeReview = () => {
    detailRequestId.current += 1;

    setSelected(null);
    setReviewDetail(null);
    setSegmentationDetail(null);
    setMriPreview("");
    setReviewNotes("");
    setActionError("");
    setActionSuccess("");
    setDetailLoading(false);
  };


  // URL preview dibersihkan setiap kali URL berubah atau halaman ditutup.
  useEffect(() => {
    return () => {
      if (mriPreview) {
        URL.revokeObjectURL(mriPreview);
      }
    };
  }, [mriPreview]);


  const handleDecision = async (
    decision: "approved" | "rejected",
  ) => {
    if (!selected || !canReview || decisionLoading) {
      return;
    }

    const notes = reviewNotes.trim();

    if (decision === "rejected" && !notes) {
      setActionError(
        "Alasan penolakan wajib diisi sebelum menolak hasil segmentasi.",
      );
      return;
    }

    if (notes.length > 5000) {
      setActionError(
        "Catatan reviewer maksimal 5.000 karakter.",
      );
      return;
    }

    setDecisionLoading(true);
    setActionError("");
    setActionSuccess("");

    try {
      const updated = await submitQualityDecision(
        selected.result_id,
        {
          status: decision,
          notes: notes || null,
        },
      );

      setReviewDetail(updated);

      setSelected((previous) =>
        previous
          ? {
              ...previous,
              status: updated.status,
              reviewer_id: updated.reviewer_id,
              reviewer_notes: updated.reviewer_notes,
              reviewed_at: updated.reviewed_at,
              version: updated.version,
            }
          : previous,
      );

      setReviewNotes(updated.reviewer_notes ?? "");

      setActionSuccess(
        decision === "approved"
          ? "Hasil segmentasi berhasil disetujui."
          : "Hasil segmentasi berhasil ditolak.",
      );

      await loadData(true);
    } catch (requestError) {
      console.error(
        "Quality decision error:",
        requestError,
      );

      setActionError(
        "Keputusan review gagal disimpan. Pastikan akun memiliki izin reviewer dan hasil segmentasi masih tersedia.",
      );
    } finally {
      setDecisionLoading(false);
    }
  };


  const maskPreview = segmentationDetail?.mask_png_base64
    ? `data:image/png;base64,${segmentationDetail.mask_png_base64}`
    : "";


  return (
    <div className="space-y-6">
      {/* PAGE HEADER */}

      <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
        <div>
          <div className="mb-2 flex items-center gap-2 text-xs font-bold uppercase tracking-[0.16em] text-emerald-700">
            <ShieldCheck size={15} />
            Research / Validation
          </div>

          <h1 className="text-3xl font-bold tracking-tight text-slate-900">
            Quality Control
          </h1>

          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-500">
            Review hasil segmentasi MRI, periksa semantic mask,
            dan dokumentasikan keputusan validasi.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadData(true)}
          disabled={refreshing || loading}
          className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 shadow-sm transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw
            size={16}
            className={refreshing ? "animate-spin" : ""}
          />
          Refresh
        </button>
      </div>


      {/* SUMMARY */}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          label="Total Results"
          value={summary.total}
          description="Hasil segmentasi yang dapat diakses"
          icon={ShieldCheck}
        />

        <SummaryCard
          label="Pending Review"
          value={summary.pending}
          description="Menunggu pemeriksaan"
          icon={Clock3}
        />

        <SummaryCard
          label="Approved"
          value={summary.approved}
          description="Versi mask telah disetujui"
          icon={CheckCircle2}
        />

        <SummaryCard
          label="Rejected"
          value={summary.rejected}
          description="Memerlukan tindak lanjut"
          icon={XCircle}
        />
      </div>


      {/* REVIEW QUEUE */}

      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-col justify-between gap-4 border-b border-slate-100 p-5 lg:flex-row lg:items-center">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              Annotation Review Queue
            </h2>

            <p className="mt-1 text-sm text-slate-500">
              Daftar hasil segmentasi berdasarkan status pemeriksaan.
            </p>
          </div>

          <div className="flex flex-col gap-3 sm:flex-row">
            <div className="relative">
              <Search
                size={17}
                className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
              />

              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Cari pasien, file, model..."
                className="w-full rounded-xl border border-slate-200 py-2.5 pl-10 pr-3 text-sm outline-none transition focus:border-emerald-500 focus:ring-2 focus:ring-emerald-100 sm:w-64"
              />
            </div>

            <select
              value={filter}
              onChange={(event) =>
                setFilter(event.target.value as StatusFilter)
              }
              className="rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm font-medium text-slate-700 outline-none focus:border-emerald-500"
            >
              <option value="all">All statuses</option>
              <option value="pending">Pending</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
            </select>
          </div>
        </div>


        {error && (
          <div className="m-5 flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
            <AlertCircle size={18} className="mt-0.5 shrink-0" />
            {error}
          </div>
        )}


        {loading ? (
          <div className="flex min-h-64 items-center justify-center gap-3 text-sm text-slate-500">
            <LoaderCircle size={20} className="animate-spin" />
            Loading review queue...
          </div>
        ) : filteredItems.length === 0 ? (
          <div className="flex min-h-64 flex-col items-center justify-center px-6 text-center">
            <div className="rounded-2xl bg-slate-100 p-4 text-slate-500">
              <ShieldCheck size={28} />
            </div>

            <h3 className="mt-4 font-semibold text-slate-800">
              No review records found
            </h3>

            <p className="mt-1 max-w-md text-sm text-slate-500">
              Tidak ada hasil segmentasi untuk filter yang dipilih.
              Hasil segmentasi baru akan muncul di sini.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-left">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-4 font-semibold">Patient</th>
                  <th className="px-5 py-4 font-semibold">MRI Image</th>
                  <th className="px-5 py-4 font-semibold">Model</th>
                  <th className="px-5 py-4 font-semibold">Version</th>
                  <th className="px-5 py-4 font-semibold">Status</th>
                  <th className="px-5 py-4 font-semibold">Created</th>
                  <th className="px-5 py-4 text-right font-semibold">Action</th>
                </tr>
              </thead>

              <tbody className="divide-y divide-slate-100">
                {filteredItems.map((item) => (
                  <tr
                    key={item.result_id}
                    className="transition hover:bg-slate-50/80"
                  >
                    <td className="px-5 py-4">
                      <p className="font-semibold text-slate-800">
                        {item.patient_code}
                      </p>

                      <p className="mt-1 text-xs text-slate-500">
                        {item.subject_label}
                      </p>
                    </td>

                    <td className="px-5 py-4">
                      <p className="max-w-52 truncate text-sm font-medium text-slate-700">
                        {item.original_filename}
                      </p>

                      <p className="mt-1 text-xs text-slate-400">
                        {item.width} × {item.height}
                      </p>
                    </td>

                    <td className="px-5 py-4">
                      <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">
                        {item.model_name}
                      </span>
                    </td>

                    <td className="px-5 py-4 text-sm text-slate-600">
                      v{item.version}
                    </td>

                    <td className="px-5 py-4">
                      <StatusBadge status={item.status} />
                    </td>

                    <td className="px-5 py-4 text-xs text-slate-500">
                      {formatDate(item.created_at)}
                    </td>

                    <td className="px-5 py-4 text-right">
                      <button
                        type="button"
                        onClick={() => void openReview(item)}
                        className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition hover:border-emerald-300 hover:bg-emerald-50 hover:text-emerald-700"
                      >
                        <Eye size={15} />
                        Review
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
          Showing {filteredItems.length} of {items.length} accessible results
        </div>
      </section>


      {/* REVIEW DETAIL MODAL */}

      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/60 p-3 backdrop-blur-sm sm:p-6">
          <div className="my-auto w-full max-w-6xl overflow-hidden rounded-2xl bg-white shadow-2xl">
            <div className="flex items-start justify-between gap-4 border-b border-slate-200 p-5">
              <div>
                <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-emerald-700">
                  <ShieldCheck size={15} />
                  Quality Review
                </div>

                <h2 className="mt-2 text-xl font-bold text-slate-900">
                  {selected.patient_code}
                </h2>

                <p className="mt-1 text-sm text-slate-500">
                  {selected.original_filename}
                </p>
              </div>

              <button
                type="button"
                onClick={closeReview}
                className="rounded-xl p-2 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
                aria-label="Close review"
              >
                <X size={21} />
              </button>
            </div>


            {detailLoading ? (
              <div className="flex min-h-80 items-center justify-center gap-3 text-sm text-slate-500">
                <LoaderCircle size={20} className="animate-spin" />
                Loading segmentation detail...
              </div>
            ) : (
              <div className="max-h-[75vh] overflow-y-auto p-5">
                {actionError && (
                  <div className="mb-5 flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
                    <AlertCircle size={18} className="shrink-0" />
                    {actionError}
                  </div>
                )}

                {actionSuccess && (
                  <div className="mb-5 flex items-start gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-700">
                    <CheckCircle2 size={18} className="shrink-0" />
                    {actionSuccess}
                  </div>
                )}


                {/* MRI AND MASK PREVIEW */}

                <div className="grid gap-5 lg:grid-cols-2">
                  <div>
                    <h3 className="mb-3 font-semibold text-slate-800">
                      Original MRI
                    </h3>

                    <div className="flex min-h-64 items-center justify-center overflow-hidden rounded-xl border border-slate-200 bg-slate-950 p-3">
                      {mriPreview ? (
                        <img
                          src={mriPreview}
                          alt="Original MRI scan"
                          className="max-h-[420px] max-w-full object-contain"
                        />
                      ) : (
                        <p className="text-sm text-slate-400">
                          MRI preview unavailable
                        </p>
                      )}
                    </div>
                  </div>

                  <div>
                    <h3 className="mb-3 font-semibold text-slate-800">
                      Semantic Segmentation Mask
                    </h3>

                    <div className="flex min-h-64 items-center justify-center overflow-hidden rounded-xl border border-slate-200 bg-slate-950 p-3">
                      {maskPreview ? (
                        <img
                          src={maskPreview}
                          alt="Semantic segmentation mask"
                          className="max-h-[420px] max-w-full object-contain"
                        />
                      ) : (
                        <p className="text-sm text-slate-400">
                          Mask preview unavailable
                        </p>
                      )}
                    </div>
                  </div>
                </div>


                {/* METADATA */}

                <div className="mt-6">
                  <h3 className="mb-3 font-semibold text-slate-800">
                    Segmentation Metadata
                  </h3>

                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    {[
                      ["Patient", selected.subject_label],
                      ["Patient Code", selected.patient_code],
                      ["Model", selected.model_name],
                      ["Result Type", selected.result_type],
                      ["Mask Version", `v${selected.version}`],
                      ["Image Size", `${selected.width} × ${selected.height}`],
                      ["Created", formatDate(selected.created_at)],
                      ["Updated", formatDate(selected.updated_at)],
                    ].map(([label, value]) => (
                      <div
                        key={label}
                        className="rounded-xl border border-slate-200 bg-slate-50 p-3"
                      >
                        <p className="text-xs text-slate-500">
                          {label}
                        </p>

                        <p className="mt-1 break-words text-sm font-semibold text-slate-800">
                          {value}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>


                {/* CLASS STATISTICS */}

                {segmentationDetail?.class_statistics && (
                  <div className="mt-6">
                    <h3 className="mb-3 font-semibold text-slate-800">
                      Class Statistics
                    </h3>

                    <pre className="overflow-x-auto rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs leading-6 text-slate-700">
                      {JSON.stringify(
                        segmentationDetail.class_statistics,
                        null,
                        2,
                      )}
                    </pre>
                  </div>
                )}


                {/* REVIEW AUDIT TRAIL */}

                <div className="mt-6">
                  <div className="mb-3 flex items-center gap-2">
                    <History size={17} className="text-slate-500" />

                    <h3 className="font-semibold text-slate-800">
                      Review Audit Trail
                    </h3>
                  </div>

                  {!reviewDetail?.events.length ? (
                    <div className="rounded-xl border border-dashed border-slate-300 p-5 text-center text-sm text-slate-500">
                      Belum ada aktivitas review untuk hasil ini.
                    </div>
                  ) : (
                    <div className="space-y-3">
                      {reviewDetail.events.map((event) => (
                        <div
                          key={event.id}
                          className="rounded-xl border border-slate-200 p-4"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2">
                              {event.previous_status && (
                                <>
                                  <StatusBadge
                                    status={event.previous_status}
                                  />
                                  <span className="text-xs text-slate-400">
                                    →
                                  </span>
                                </>
                              )}

                              <StatusBadge status={event.new_status} />

                              <span className="text-xs text-slate-500">
                                Version v{event.segmentation_version}
                              </span>
                            </div>

                            <span className="text-xs text-slate-500">
                              {formatDate(event.created_at)}
                            </span>
                          </div>

                          <p className="mt-2 text-xs text-slate-500">
                            Actor ID: {event.actor_id ?? "Unavailable"}
                          </p>

                          {event.notes && (
                            <p className="mt-2 whitespace-pre-wrap text-sm text-slate-700">
                              {event.notes}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>


                {/* REVIEW DECISION */}

                <div className="mt-6 rounded-2xl border border-slate-200 p-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h3 className="font-semibold text-slate-900">
                        Review Decision
                      </h3>

                      <p className="mt-1 text-sm text-slate-500">
                        Current review status
                      </p>
                    </div>

                    <StatusBadge
                      status={reviewDetail?.status ?? selected.status}
                    />
                  </div>

                  {reviewDetail?.reviewed_at && (
                    <p className="mt-3 text-xs text-slate-500">
                      Last reviewed: {formatDate(reviewDetail.reviewed_at)}
                    </p>
                  )}

                  <label className="mt-5 block text-sm font-medium text-slate-700">
                    Reviewer Notes
                    {canReview && (
                      <span className="ml-1 text-slate-400">
                        (required for rejection)
                      </span>
                    )}
                  </label>

                  <textarea
                    value={reviewNotes}
                    onChange={(event) =>
                      setReviewNotes(event.target.value)
                    }
                    rows={4}
                    maxLength={5000}
                    disabled={!canReview || decisionLoading}
                    placeholder={
                      canReview
                        ? "Tambahkan catatan hasil pemeriksaan..."
                        : "Akun ini hanya memiliki akses baca."
                    }
                    className="mt-2 w-full resize-y rounded-xl border border-slate-200 p-3 text-sm outline-none transition focus:border-emerald-500 focus:ring-2 focus:ring-emerald-100 disabled:bg-slate-50"
                  />

                  <div className="mt-2 text-right text-xs text-slate-400">
                    {reviewNotes.length}/5000 karakter
                  </div>

                  <div className="mt-4 flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                    <p className="text-xs text-slate-500">
                      {canReview
                        ? "Keputusan akan dicatat dalam audit trail."
                        : "Hanya Admin dan Researcher yang dapat memberikan keputusan."}
                    </p>

                    {canReview && (
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          disabled={decisionLoading}
                          onClick={() =>
                            void handleDecision("rejected")
                          }
                          className="inline-flex items-center justify-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm font-semibold text-rose-700 transition hover:bg-rose-100 disabled:opacity-50"
                        >
                          {decisionLoading ? (
                            <LoaderCircle
                              size={16}
                              className="animate-spin"
                            />
                          ) : (
                            <XCircle size={16} />
                          )}
                          Reject
                        </button>

                        <button
                          type="button"
                          disabled={decisionLoading}
                          onClick={() =>
                            void handleDecision("approved")
                          }
                          className="inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-800 disabled:opacity-50"
                        >
                          {decisionLoading ? (
                            <LoaderCircle
                              size={16}
                              className="animate-spin"
                            />
                          ) : (
                            <Check size={16} />
                          )}
                          Approve
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
