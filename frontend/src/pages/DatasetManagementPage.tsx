
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  Database,
  FileImage,
  Fingerprint,
  Plus,
  RefreshCw,
  ShieldCheck,
  Layers3,
  ChevronDown,
  ChevronUp,
  AlertCircle,
  CheckCircle2,
  XCircle,
  FileWarning,
  SearchCheck,
  Clock3,
} from "lucide-react";

import { apiClient } from "../services/api";

import {
  datasetApi,
} from "../services/datasetApi";

import type {
  DatasetIntegrityResponse,
  DatasetIntegrityStatus,
} from "../services/datasetApi";

import { useAuth } from "../context/AuthContext";

import type {
  Dataset,
  DatasetListItem,
  DatasetVersion,
} from "../types/dataset";

import "./DatasetManagementPage.css";


interface PatientItem {
  id: string;
  patient_code: string;
  subject_label: string;
}


interface MRIItem {
  id: string;
  patient_id: string;
  original_filename: string;
  file_size: number;
  width: number;
  height: number;
  slice_number: number;
  created_at: string;
}


function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) {
    return "Unknown size";
  }

  if (bytes < 1024) {
    return `${bytes} B`;
  }

  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }

  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}


function formatDate(value: string): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "-";
  }

  return date.toLocaleString("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}


function getErrorMessage(
  error: unknown,
  fallback: string,
): string {
  if (
    typeof error === "object" &&
    error !== null &&
    "response" in error
  ) {
    const response = (
      error as {
        response?: {
          data?: {
            detail?: string;
          };
        };
      }
    ).response;

    if (response?.data?.detail) {
      return response.data.detail;
    }
  }

  return fallback;
}


function getIntegrityStatusLabel(
  status: DatasetIntegrityStatus,
): string {
  switch (status) {
    case "matched":
      return "Cocok";

    case "mismatched":
      return "Berubah";

    case "missing":
      return "File hilang";

    case "unverifiable":
      return "Tidak dapat diverifikasi";

    default:
      return "Tidak diketahui";
  }
}


function getIntegrityStatusClass(
  status: DatasetIntegrityStatus,
): string {
  switch (status) {
    case "matched":
      return "dataset-integrity-status-matched";

    case "mismatched":
      return "dataset-integrity-status-mismatched";

    case "missing":
      return "dataset-integrity-status-missing";

    case "unverifiable":
      return "dataset-integrity-status-unverifiable";

    default:
      return "";
  }
}


export default function DatasetManagementPage() {
  const { user } = useAuth();

  const isManager =
    user?.role === "admin" ||
    (user?.role === "researcher" || user?.role === "examiner");


  const [datasets, setDatasets] = useState<
    DatasetListItem[]
  >([]);

  const [patients, setPatients] = useState<
    PatientItem[]
  >([]);

  const [mriImages, setMriImages] = useState<
    MRIItem[]
  >([]);


  const [selectedPatient, setSelectedPatient] =
    useState("");

  const [selectedImages, setSelectedImages] =
    useState<string[]>([]);

  const [datasetName, setDatasetName] =
    useState("");

  const [description, setDescription] =
    useState("");

  const [changelog, setChangelog] =
    useState("");


  const [selectedDataset, setSelectedDataset] =
    useState<Dataset | null>(null);

  const [expandedDataset, setExpandedDataset] =
    useState<string | null>(null);


  const [integrityResults, setIntegrityResults] =
    useState<Record<string, DatasetIntegrityResponse>>(
      {},
    );

  const [verifyingVersionId, setVerifyingVersionId] =
    useState<string | null>(null);


  const [loading, setLoading] = useState(true);

  const [loadingImages, setLoadingImages] =
    useState(false);

  const [saving, setSaving] = useState(false);


  const [error, setError] = useState("");

  const [success, setSuccess] = useState("");


  const loadDatasets = useCallback(async () => {
    try {
      setLoading(true);
      setError("");

      const result = await datasetApi.list();

      setDatasets(result);
    } catch (err: unknown) {
      setError(
        getErrorMessage(
          err,
          "Gagal memuat daftar dataset.",
        ),
      );
    } finally {
      setLoading(false);
    }
  }, []);


  const loadPatients = useCallback(async () => {
    try {
      const response = await apiClient.get<
        PatientItem[]
      >("/patients/");

      setPatients(response.data);
    } catch (err: unknown) {
      setError(
        getErrorMessage(
          err,
          "Gagal memuat daftar pasien.",
        ),
      );
    }
  }, []);


  const loadPatientMRI = useCallback(
    async (patientId: string) => {
      if (!patientId) {
        setMriImages([]);
        setSelectedImages([]);
        return;
      }

      try {
        setLoadingImages(true);
        setSelectedImages([]);

        const response = await apiClient.get<{
          items: MRIItem[];
          total: number;
        }>(
          `/mri/patient/${patientId}`,
        );

        setMriImages(response.data.items);
      } catch (err: unknown) {
        setError(
          getErrorMessage(
            err,
            "Gagal memuat MRI pasien.",
          ),
        );

        setMriImages([]);
      } finally {
        setLoadingImages(false);
      }
    },
    [],
  );


  useEffect(() => {
    void loadDatasets();
    void loadPatients();
  }, [loadDatasets, loadPatients]);


  useEffect(() => {
    void loadPatientMRI(selectedPatient);
  }, [selectedPatient, loadPatientMRI]);


  const selectedCount = selectedImages.length;


  const selectedBytes = useMemo(() => {
    return mriImages
      .filter((item) =>
        selectedImages.includes(item.id),
      )
      .reduce(
        (total, item) => total + item.file_size,
        0,
      );
  }, [mriImages, selectedImages]);


  function toggleImage(imageId: string) {
    setSelectedImages((current) => {
      if (current.includes(imageId)) {
        return current.filter(
          (id) => id !== imageId,
        );
      }

      return [...current, imageId];
    });
  }


  async function handleCreateDataset() {
    if (!datasetName.trim()) {
      setError("Nama dataset wajib diisi.");
      return;
    }

    if (selectedImages.length === 0) {
      setError(
        "Pilih minimal satu gambar MRI.",
      );
      return;
    }

    try {
      setSaving(true);
      setError("");
      setSuccess("");

      await datasetApi.create({
        name: datasetName.trim(),
        description:
          description.trim() || undefined,
        image_ids: selectedImages,
      });

      setDatasetName("");
      setDescription("");
      setSelectedImages([]);
      setSelectedPatient("");

      setSuccess(
        "Dataset dan versi pertama berhasil dibuat.",
      );

      await loadDatasets();
    } catch (err: unknown) {
      setError(
        getErrorMessage(
          err,
          "Gagal membuat dataset.",
        ),
      );
    } finally {
      setSaving(false);
    }
  }


  async function handleOpenDataset(
    datasetId: string,
  ) {
    try {
      setError("");

      if (expandedDataset === datasetId) {
        setExpandedDataset(null);
        return;
      }

      const detail = await datasetApi.detail(
        datasetId,
      );

      setSelectedDataset(detail);
      setExpandedDataset(datasetId);
    } catch (err: unknown) {
      setError(
        getErrorMessage(
          err,
          "Gagal memuat detail dataset.",
        ),
      );
    }
  }


  async function handleCreateVersion(
    dataset: DatasetListItem,
  ) {
    if (selectedImages.length === 0) {
      setError(
        "Pilih MRI terlebih dahulu untuk versi baru.",
      );
      return;
    }

    try {
      setSaving(true);
      setError("");
      setSuccess("");

      await datasetApi.createVersion(
        dataset.id,
        {
          changelog:
            changelog.trim() ||
            "Dataset version update",
          image_ids: selectedImages,
        },
      );

      setChangelog("");
      setSelectedImages([]);

      setSuccess(
        `Versi baru dataset "${dataset.name}" berhasil dibuat.`,
      );

      await loadDatasets();

      const detail = await datasetApi.detail(
        dataset.id,
      );

      setSelectedDataset(detail);
      setExpandedDataset(dataset.id);
    } catch (err: unknown) {
      setError(
        getErrorMessage(
          err,
          "Gagal membuat versi dataset.",
        ),
      );
    } finally {
      setSaving(false);
    }
  }


  async function handleVerifyIntegrity(
    datasetId: string,
    version: DatasetVersion,
  ) {
    try {
      setVerifyingVersionId(version.id);
      setError("");
      setSuccess("");

      const result = await datasetApi.verifyVersion(
        datasetId,
        version.id,
      );

      setIntegrityResults((current) => ({
        ...current,
        [version.id]: result,
      }));

      if (result.integrity_ok) {
        setSuccess(
          `Integritas Version ${result.version_number} terverifikasi. Semua file cocok dengan checksum snapshot.`,
        );
      } else {
        setError(
          `Verifikasi Version ${result.version_number} selesai. Ditemukan file yang bermasalah.`,
        );
      }
    } catch (err: unknown) {
      setError(
        getErrorMessage(
          err,
          "Gagal melakukan verifikasi integritas dataset.",
        ),
      );
    } finally {
      setVerifyingVersionId(null);
    }
  }


  function renderIntegrityResult(
    result: DatasetIntegrityResponse,
  ) {
    const summary = result.summary;

    return (
      <div className="dataset-integrity-result">
        <div className="dataset-integrity-result-header">
          <div>
            <h4>
              <Fingerprint size={17} />
              Integrity verification result
            </h4>

            <span>
              <Clock3 size={14} />
              {formatDate(result.verified_at)}
            </span>
          </div>

          <span
            className={
              result.integrity_ok
                ? "dataset-integrity-overall-success"
                : "dataset-integrity-overall-warning"
            }
          >
            {result.integrity_ok
              ? "Integrity verified"
              : "Integrity issue detected"}
          </span>
        </div>


        <div className="dataset-integrity-summary">
          <div>
            <strong>{summary.total}</strong>
            <span>Total files</span>
          </div>

          <div className="integrity-summary-matched">
            <strong>{summary.matched}</strong>
            <span>Matched</span>
          </div>

          <div className="integrity-summary-mismatched">
            <strong>{summary.mismatched}</strong>
            <span>Changed</span>
          </div>

          <div className="integrity-summary-missing">
            <strong>{summary.missing}</strong>
            <span>Missing</span>
          </div>

          <div className="integrity-summary-unverifiable">
            <strong>{summary.unverifiable}</strong>
            <span>Unverifiable</span>
          </div>
        </div>


        <div className="dataset-integrity-files">
          {result.files.map((file) => (
            <div
              className="dataset-integrity-file"
              key={file.image_id}
            >
              <div className="dataset-integrity-file-heading">
                <div>
                  {file.status === "matched" ? (
                    <CheckCircle2 size={17} />
                  ) : file.status === "unverifiable" ? (
                    <FileWarning size={17} />
                  ) : (
                    <XCircle size={17} />
                  )}

                  <strong>
                    {file.original_filename}
                  </strong>
                </div>

                <span
                  className={`dataset-integrity-status ${getIntegrityStatusClass(
                    file.status,
                  )}`}
                >
                  {getIntegrityStatusLabel(file.status)}
                </span>
              </div>


              <div className="dataset-integrity-checksum">
                <span>Snapshot SHA-256</span>

                <code>
                  {file.stored_checksum || "Tidak tersedia"}
                </code>
              </div>

              <div className="dataset-integrity-checksum">
                <span>Actual SHA-256</span>

                <code>
                  {file.actual_checksum || "Tidak tersedia"}
                </code>
              </div>

              {file.message && (
                <p className="dataset-integrity-message">
                  {file.message}
                </p>
              )}
            </div>
          ))}

          {result.files.length === 0 && (
            <p className="dataset-empty">
              Tidak ada file untuk diverifikasi.
            </p>
          )}
        </div>
      </div>
    );
  }


  function renderVersion(
    version: DatasetVersion,
    datasetId: string,
  ) {
    const integrityResult =
      integrityResults[version.id];

    const isVerifying =
      verifyingVersionId === version.id;

    return (
      <div
        className="dataset-version"
        key={version.id}
      >
        <div className="dataset-version-header">
          <div>
            <strong>
              Version {version.version_number}
            </strong>

            <span>
              {formatDate(version.created_at)}
            </span>
          </div>

          <span className="dataset-image-count">
            {version.images.length} MRI
          </span>
        </div>


        {version.changelog && (
          <p className="dataset-changelog">
            {version.changelog}
          </p>
        )}


        <div className="dataset-image-list">
          {version.images.map((image) => (
            <div
              className="dataset-image-row"
              key={image.id}
            >
              <FileImage size={18} />

              <div className="dataset-image-info">
                <strong>
                  {image.original_filename}
                </strong>

                <span>
                  {image.width} × {image.height}
                  {" · "}
                  {formatBytes(image.file_size)}
                </span>

                <code>
                  SHA-256: {image.sha256}
                </code>
              </div>
            </div>
          ))}

          {version.images.length === 0 && (
            <p className="dataset-empty">
              Tidak ada MRI yang dapat ditampilkan.
            </p>
          )}
        </div>


        <div className="dataset-version-integrity-action">
          {isManager && (
            <button
              className="dataset-secondary-button"
              onClick={() =>
                void handleVerifyIntegrity(
                  datasetId,
                  version,
                )
              }
              disabled={isVerifying}
            >
              {isVerifying ? (
                <RefreshCw
                  size={16}
                  className="dataset-spin"
                />
              ) : (
                <SearchCheck size={16} />
              )}

              {isVerifying
                ? "Verifying..."
                : "Verify File Integrity"}
            </button>
          )}
        </div>


        {integrityResult &&
          renderIntegrityResult(integrityResult)}
      </div>
    );
  }


  return (
    <div className="dataset-page">
      <div className="dataset-page-header">
        <div>
          <div className="dataset-eyebrow">
            <Database size={15} />
            RESEARCH DATA MANAGEMENT
          </div>

          <h1>Dataset Management</h1>

          <p>
            Kelola kumpulan MRI, versi dataset,
            dan integritas file penelitian.
          </p>
        </div>

        <button
          className="dataset-refresh-button"
          onClick={() => void loadDatasets()}
          disabled={loading}
        >
          <RefreshCw
            size={16}
            className={loading ? "dataset-spin" : ""}
          />
          Refresh
        </button>
      </div>


      {error && (
        <div className="dataset-alert dataset-alert-error">
          <AlertCircle size={18} />
          {error}
        </div>
      )}

      {success && (
        <div className="dataset-alert dataset-alert-success">
          <ShieldCheck size={18} />
          {success}
        </div>
      )}


      {isManager && (
        <section className="dataset-panel">
          <div className="dataset-section-heading">
            <div>
              <h2>
                <Plus size={19} />
                Create Dataset
              </h2>

              <p>
                Buat dataset baru dari MRI yang tersedia.
              </p>
            </div>
          </div>


          <div className="dataset-form">
            <label>
              Dataset name

              <input
                value={datasetName}
                onChange={(event) =>
                  setDatasetName(event.target.value)
                }
                placeholder="Contoh: Brain MRI Research Dataset"
                maxLength={150}
              />
            </label>


            <label>
              Description

              <textarea
                value={description}
                onChange={(event) =>
                  setDescription(event.target.value)
                }
                placeholder="Deskripsi dataset..."
                rows={3}
              />
            </label>


            <label>
              Select patient

              <select
                value={selectedPatient}
                onChange={(event) =>
                  setSelectedPatient(event.target.value)
                }
              >
                <option value="">
                  Select patient
                </option>

                {patients.map((patient) => (
                  <option
                    key={patient.id}
                    value={patient.id}
                  >
                    {patient.patient_code}
                    {" — "}
                    {patient.subject_label}
                  </option>
                ))}
              </select>
            </label>


            <div className="dataset-picker-heading">
              <strong>Select MRI images</strong>

              <span>
                {selectedCount} selected
                {" · "}
                {formatBytes(selectedBytes)}
              </span>
            </div>


            {loadingImages ? (
              <div className="dataset-loading">
                Loading MRI images...
              </div>
            ) : (
              <div className="dataset-mri-picker">
                {mriImages.map((image) => (
                  <label
                    className="dataset-mri-option"
                    key={image.id}
                  >
                    <input
                      type="checkbox"
                      checked={selectedImages.includes(
                        image.id,
                      )}
                      onChange={() =>
                        toggleImage(image.id)
                      }
                    />

                    <FileImage size={19} />

                    <span>
                      <strong>
                        {image.original_filename}
                      </strong>

                      <small>
                        Slice {image.slice_number}
                        {" · "}
                        {image.width} × {image.height}
                        {" · "}
                        {formatBytes(image.file_size)}
                      </small>
                    </span>
                  </label>
                ))}


                {selectedPatient &&
                  mriImages.length === 0 && (
                    <p className="dataset-empty">
                      Tidak ada MRI untuk pasien ini.
                    </p>
                  )}

                {!selectedPatient && (
                  <p className="dataset-empty">
                    Pilih pasien untuk melihat MRI.
                  </p>
                )}
              </div>
            )}


            <button
              className="dataset-primary-button"
              onClick={() =>
                void handleCreateDataset()
              }
              disabled={
                saving ||
                !datasetName.trim() ||
                selectedImages.length === 0
              }
            >
              <Plus size={17} />

              {saving
                ? "Saving..."
                : "Create Dataset"}
            </button>
          </div>
        </section>
      )}


      <section className="dataset-panel">
        <div className="dataset-section-heading">
          <div>
            <h2>
              <Layers3 size={19} />
              Available Datasets
            </h2>

            <p>
              Dataset dan versi yang dapat kamu akses.
            </p>
          </div>

          <span className="dataset-total">
            {datasets.length} datasets
          </span>
        </div>


        {loading ? (
          <div className="dataset-loading">
            Loading datasets...
          </div>
        ) : datasets.length === 0 ? (
          <div className="dataset-empty-state">
            <Database size={34} />

            <strong>No datasets found</strong>

            <span>
              Dataset yang dapat diakses akan muncul di sini.
            </span>
          </div>
        ) : (
          <div className="dataset-list">
            {datasets.map((dataset) => {
              const expanded =
                expandedDataset === dataset.id;

              const detail =
                selectedDataset?.id === dataset.id
                  ? selectedDataset
                  : null;


              return (
                <article
                  className="dataset-card"
                  key={dataset.id}
                >
                  <div className="dataset-card-main">
                    <div className="dataset-card-icon">
                      <Database size={22} />
                    </div>


                    <div className="dataset-card-info">
                      <h3>{dataset.name}</h3>

                      <p>
                        {dataset.description ||
                          "No description"}
                      </p>

                      <div className="dataset-meta">
                        <span>
                          Version {dataset.latest_version_number}
                        </span>

                        <span>
                          {dataset.image_count} MRI
                        </span>

                        <span>
                          {formatDate(dataset.created_at)}
                        </span>
                      </div>
                    </div>


                    <button
                      className="dataset-expand-button"
                      onClick={() =>
                        void handleOpenDataset(dataset.id)
                      }
                    >
                      {expanded ? (
                        <ChevronUp size={19} />
                      ) : (
                        <ChevronDown size={19} />
                      )}

                      Details
                    </button>
                  </div>


                  {expanded && detail && (
                    <div className="dataset-card-details">
                      {detail.versions.map((version) =>
                        renderVersion(
                          version,
                          dataset.id,
                        ),
                      )}


                      {isManager && (
                        <div className="dataset-new-version">
                          <h4>Create new version</h4>

                          <p>
                            Pilih pasien dan MRI pada formulir
                            di atas, lalu buat versi berikutnya.
                          </p>

                          <input
                            value={changelog}
                            onChange={(event) =>
                              setChangelog(event.target.value)
                            }
                            placeholder="Version changelog"
                          />

                          <button
                            className="dataset-secondary-button"
                            onClick={() =>
                              void handleCreateVersion(dataset)
                            }
                            disabled={
                              saving ||
                              selectedImages.length === 0
                            }
                          >
                            <Plus size={16} />

                            Create Version
                          </button>
                        </div>
                      )}
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </section>


      <div className="dataset-integrity-note">
        <Fingerprint size={20} />

        <div>
          <strong>File integrity protection</strong>

          <p>
            Setiap versi dataset menyimpan checksum SHA-256,
            nama file, ukuran, dan dimensi MRI sebagai
            snapshot. Gunakan Verify File Integrity untuk
            membandingkan file saat ini dengan checksum
            yang tersimpan pada snapshot.
          </p>
        </div>
      </div>
    </div>
  );
}
