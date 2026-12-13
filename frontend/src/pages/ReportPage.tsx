
import {
  useCallback,
  useEffect,
  useState,
} from "react";

import { Link } from "react-router-dom";

import {
  Activity,
  Download,
  FileSpreadsheet,
  FileText,
  History,
  LoaderCircle,
  RefreshCw,
} from "lucide-react";

import { getPatients, getPatientMRI, getImageEvaluations } from "../services/segmentationApi";

import {
  downloadEvaluationReport,
  getReportHistory,
} from "../services/reportApi";

import type {
  PatientSummary,
  MRIImage,
} from "../types/segmentation";

import type {
  ReportEvaluationRecord,
  ReportExportRecord,
  ReportFormat,
} from "../types/report";


function getErrorMessage(error: unknown): string {
  const value = error as {
    response?: {
      data?: {
        detail?: string;
      };
    };
    message?: string;
  };

  return (
    value?.response?.data?.detail ||
    value?.message ||
    "Terjadi kesalahan saat memproses laporan."
  );
}


function formatDate(value: string): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "-";
  }

  return new Intl.DateTimeFormat("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}


function modelNames(
  record: ReportEvaluationRecord,
): string[] {
  const models = record.evaluation_data?.models;

  if (!models || typeof models !== "object") {
    return [];
  }

  return Object.keys(models);
}


export default function ReportPage() {
  const [patients, setPatients] = useState<
    PatientSummary[]
  >([]);

  const [mriImages, setMriImages] = useState<
    MRIImage[]
  >([]);

  const [evaluations, setEvaluations] = useState<
    ReportEvaluationRecord[]
  >([]);

  const [history, setHistory] = useState<
    ReportExportRecord[]
  >([]);

  const [selectedPatient, setSelectedPatient] =
    useState("");

  const [selectedMRI, setSelectedMRI] =
    useState("");

  const [selectedEvaluation, setSelectedEvaluation] =
    useState("");

  const [loadingPatients, setLoadingPatients] =
    useState(true);

  const [loadingMRI, setLoadingMRI] =
    useState(false);

  const [loadingEvaluations, setLoadingEvaluations] =
    useState(false);

  const [loadingHistory, setLoadingHistory] =
    useState(false);

  const [exporting, setExporting] =
    useState<ReportFormat | null>(null);

  const [error, setError] = useState("");

  const [success, setSuccess] = useState("");

  const loadHistory = useCallback(async () => {
    setLoadingHistory(true);

    try {
      const data = await getReportHistory();
      setHistory(data);
    } catch (loadError) {
      setError(getErrorMessage(loadError));
    } finally {
      setLoadingHistory(false);
    }
  }, []);

  useEffect(() => {
    let active = true;

    async function loadInitialData() {
      setLoadingPatients(true);
      setError("");

      try {
        const [patientData, historyData] =
          await Promise.all([
            getPatients(),
            getReportHistory(),
          ]);

        if (!active) return;

        setPatients(patientData);
        setHistory(historyData);
      } catch (loadError) {
        if (active) {
          setError(getErrorMessage(loadError));
        }
      } finally {
        if (active) {
          setLoadingPatients(false);
          setLoadingHistory(false);
        }
      }
    }

    void loadInitialData();

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;

    setMriImages([]);
    setEvaluations([]);
    setSelectedMRI("");
    setSelectedEvaluation("");

    if (!selectedPatient) {
      return;
    }

    async function loadMRI() {
      setLoadingMRI(true);
      setError("");

      try {
        const data = await getPatientMRI(
          selectedPatient,
        );

        if (!active) return;

        setMriImages(data);

        if (data.length > 0) {
          setSelectedMRI(data[0].id);
        }
      } catch (loadError) {
        if (active) {
          setError(getErrorMessage(loadError));
        }
      } finally {
        if (active) {
          setLoadingMRI(false);
        }
      }
    }

    void loadMRI();

    return () => {
      active = false;
    };
  }, [selectedPatient]);

  useEffect(() => {
    let active = true;

    setEvaluations([]);
    setSelectedEvaluation("");

    if (!selectedMRI) {
      return;
    }

    async function loadEvaluations() {
      setLoadingEvaluations(true);
      setError("");

      try {
        const data = await getImageEvaluations(
          selectedMRI,
        );

        if (!active) return;

        setEvaluations(data);

        if (data.length > 0) {
          setSelectedEvaluation(data[0].id);
        }
      } catch (loadError) {
        if (active) {
          setError(getErrorMessage(loadError));
        }
      } finally {
        if (active) {
          setLoadingEvaluations(false);
        }
      }
    }

    void loadEvaluations();

    return () => {
      active = false;
    };
  }, [selectedMRI]);

  async function handleDownloadHistory(item: ReportExportRecord) {
    setExporting(item.file_format);
    setError("");
    try {
      await downloadEvaluationReport(item.evaluation_result_id, item.file_format);
      setSuccess(`Laporan ${item.file_format.toUpperCase()} berhasil diunduh ulang dari evaluation snapshot.`);
    } catch (downloadError) {
      setError(getErrorMessage(downloadError));
    } finally {
      setExporting(null);
    }
  }

  async function handleExport(
    format: ReportFormat,
  ) {
    if (!selectedEvaluation) {
      setError("Pilih hasil evaluasi terlebih dahulu.");
      return;
    }

    setExporting(format);
    setError("");
    setSuccess("");

    try {
      await downloadEvaluationReport(
        selectedEvaluation,
        format,
      );

      setSuccess(
        `Laporan ${format.toUpperCase()} berhasil dibuat.`,
      );

      await loadHistory();
    } catch (exportError) {
      setError(getErrorMessage(exportError));
    } finally {
      setExporting(null);
    }
  }

  const selectedRecord = evaluations.find(
    (item) => item.id === selectedEvaluation,
  );

  return (
    <main className="space-y-6">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-emerald-700">
            RESEARCH / REPORTING
          </p>

          <h1 className="mt-1 text-2xl font-bold text-slate-900">
            Reporting & Export
          </h1>

          <p className="mt-1 text-sm text-slate-500">
            Generate research reports from saved
            segmentation evaluations.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadHistory()}
          disabled={loadingHistory}
          className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw
            size={16}
            className={
              loadingHistory ? "animate-spin" : ""
            }
          />
          Refresh history
        </button>
      </header>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      {success && (
        <div
          role="status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700"
        >
          {success}
        </div>
      )}

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-5 flex items-center gap-3">
          <div className="rounded-xl bg-emerald-50 p-2.5 text-emerald-700">
            <FileText size={21} />
          </div>

          <div>
            <h2 className="font-semibold text-slate-900">
              Generate evaluation report
            </h2>

            <p className="text-xs text-slate-500">
              Select an existing evaluation snapshot.
            </p>
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          <label className="space-y-2">
            <span className="text-sm font-medium text-slate-700">
              Patient
            </span>

            <select
              value={selectedPatient}
              onChange={(event) =>
                setSelectedPatient(event.target.value)
              }
              disabled={loadingPatients}
              className="w-full rounded-xl border border-slate-200 bg-white px-3 py-3 text-sm outline-none focus:border-emerald-500"
            >
              <option value="">
                {loadingPatients
                  ? "Loading patients..."
                  : "Select patient"}
              </option>

              {patients.map((patient) => (
                <option
                  key={patient.id}
                  value={patient.id}
                >
                  {patient.patient_code} —{" "}
                  {patient.subject_label}
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-2">
            <span className="text-sm font-medium text-slate-700">
              MRI image
            </span>

            <select
              value={selectedMRI}
              onChange={(event) =>
                setSelectedMRI(event.target.value)
              }
              disabled={
                loadingMRI ||
                mriImages.length === 0
              }
              className="w-full rounded-xl border border-slate-200 bg-white px-3 py-3 text-sm outline-none focus:border-emerald-500"
            >
              <option value="">
                {loadingMRI
                  ? "Loading MRI..."
                  : "Select MRI"}
              </option>

              {mriImages.map((image) => (
                <option
                  key={image.id}
                  value={image.id}
                >
                  {image.original_filename}
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-2">
            <span className="text-sm font-medium text-slate-700">
              Evaluation
            </span>

            <select
              value={selectedEvaluation}
              onChange={(event) =>
                setSelectedEvaluation(event.target.value)
              }
              disabled={
                loadingEvaluations ||
                evaluations.length === 0
              }
              className="w-full rounded-xl border border-slate-200 bg-white px-3 py-3 text-sm outline-none focus:border-emerald-500"
            >
              <option value="">
                {loadingEvaluations
                  ? "Loading evaluations..."
                  : "Select evaluation"}
              </option>

              {evaluations.map((evaluation) => (
                <option
                  key={evaluation.id}
                  value={evaluation.id}
                >
                  {formatDate(evaluation.created_at)}
                  {" — "}
                  {modelNames(evaluation).join(", ") ||
                    "Evaluation"}
                </option>
              ))}
            </select>
          </label>
        </div>

        {selectedMRI && !loadingEvaluations && evaluations.length === 0 && (
          <div className="mt-5 rounded-xl border border-amber-200 bg-amber-50 p-4">
            <p className="text-sm font-semibold text-amber-900">Belum ada evaluation snapshot untuk MRI ini.</p>
            <p className="mt-1 text-sm leading-6 text-amber-800">Buat ground-truth annotation bertipe manual/edited, jalankan prediksi model, lalu simpan evaluasi dari Model Comparison & Evaluation. Setelah evaluation tersimpan, data akan muncul di sini untuk ekspor.</p>
            <Link to="/comparison" className="mt-3 inline-flex items-center gap-2 rounded-lg bg-amber-900 px-3 py-2 text-sm font-semibold text-white">Buka Model Comparison <Activity size={15}/></Link>
          </div>
        )}

        {selectedRecord && (
          <div className="mt-5 rounded-xl bg-slate-50 p-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
              <Activity size={16} />
              Evaluation snapshot
            </div>

            <div className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <p className="text-xs text-slate-500">
                  Ground truth version
                </p>

                <p className="mt-1 font-medium text-slate-800">
                  v{selectedRecord.ground_truth_version}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-500">
                  Evaluated models
                </p>

                <p className="mt-1 font-medium text-slate-800">
                  {modelNames(selectedRecord).join(", ") ||
                    "Unavailable"}
                </p>
              </div>
            </div>
          </div>
        )}

        <div className="mt-5 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => void handleExport("pdf")}
            disabled={
              !selectedEvaluation || exporting !== null
            }
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-800 px-4 py-3 text-sm font-semibold text-white hover:bg-emerald-900 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {exporting === "pdf" ? (
              <LoaderCircle
                size={17}
                className="animate-spin"
              />
            ) : (
              <FileText size={17} />
            )}

            Export PDF
          </button>

          <button
            type="button"
            onClick={() => void handleExport("csv")}
            disabled={
              !selectedEvaluation || exporting !== null
            }
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {exporting === "csv" ? (
              <LoaderCircle
                size={17}
                className="animate-spin"
              />
            ) : (
              <FileSpreadsheet size={17} />
            )}

            Export CSV
          </button>
        </div>

        {!loadingPatients &&
          patients.length === 0 && (
            <p className="mt-4 text-sm text-slate-500">
              No accessible patients are available.
            </p>
          )}

        {selectedMRI &&
          !loadingEvaluations &&
          evaluations.length === 0 && (
            <p className="mt-4 text-sm text-amber-700">
              No saved evaluations for this MRI.
              Create an evaluation before exporting a report.
            </p>
          )}
      </section>

      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center gap-3 border-b border-slate-100 p-5">
          <div className="rounded-xl bg-blue-50 p-2.5 text-blue-700">
            <History size={20} />
          </div>

          <div>
            <h2 className="font-semibold text-slate-900">
              Report export history
            </h2>

            <p className="text-xs text-slate-500">
              Previously generated PDF and CSV reports.
            </p>
          </div>
        </div>

        {loadingHistory ? (
          <div className="flex min-h-32 items-center justify-center gap-2 text-sm text-slate-500">
            <LoaderCircle
              size={18}
              className="animate-spin"
            />
            Loading export history...
          </div>
        ) : history.length === 0 ? (
          <div className="p-8 text-center">
            <History
              size={28}
              className="mx-auto text-slate-300"
            />

            <p className="mt-3 text-sm font-medium text-slate-700">
              No reports generated yet
            </p>

            <p className="mt-1 text-xs text-slate-500">
              Generated exports will appear here.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">
                    File
                  </th>

                  <th className="px-5 py-3">
                    Format
                  </th>

                  <th className="px-5 py-3">
                    Created
                  </th>

                  <th className="px-5 py-3">
                    Evaluation ID
                  </th>
                  <th className="px-5 py-3">Action</th>
                </tr>
              </thead>

              <tbody className="divide-y divide-slate-100">
                {history.map((item) => (
                  <tr key={item.id}>
                    <td className="px-5 py-4 font-medium text-slate-800">
                      {item.file_name}
                    </td>

                    <td className="px-5 py-4">
                      <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold uppercase text-slate-700">
                        {item.file_format}
                      </span>
                    </td>

                    <td className="whitespace-nowrap px-5 py-4 text-slate-500">
                      {formatDate(item.created_at)}
                    </td>

                    <td className="max-w-48 truncate px-5 py-4 font-mono text-xs text-slate-500">
                      {item.evaluation_result_id}
                    </td>
                    <td className="px-5 py-4">
                      <button type="button" onClick={() => void handleDownloadHistory(item)} disabled={exporting !== null} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"><Download size={14}/> Download again</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
