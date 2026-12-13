
import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Image as ImageIcon,
  RefreshCw,
  ShieldCheck,
  SlidersHorizontal,
  Trash2,
} from "lucide-react";

import { useAuth } from "../context/AuthContext";

import {
  getMRIImageBlob,
  getPatientMRI,
  getPatients,
} from "../services/segmentationApi";

import type {
  MRIImage,
  PatientSummary,
} from "../types/segmentation";

import {
  createMRI2DPreprocessingPreview,
  saveMRI2DPreprocessing,
  getMRI2DPreprocessingHistory,
  deleteMRI2DPreprocessing,
} from "../services/preprocessingApi";

import type {
  ContrastMethod,
  DenoiseMethod,
  MRI2DPreprocessingPayload,
  MRI2DPreprocessingResponse,
  NormalizationMethod,
  PreprocessingProfile,
} from "../services/preprocessingApi";

import "./MRI2DPreprocessingPage.css";

function getErrorMessage(
  error: unknown,
  fallback: string,
): string {
  if (
    typeof error === "object"
    && error !== null
    && "response" in error
  ) {
    const response = (
      error as {
        response?: {
          data?: {
            detail?: unknown;
          };
        };
      }
    ).response;

    if (typeof response?.data?.detail === "string") {
      return response.data.detail;
    }
  }

  if (error instanceof Error) {
    return error.message;
  }

  return fallback;
}

export default function MRI2DPreprocessingPage() {
  const { user } = useAuth();
  const canManagePreprocessing = user?.role === "admin" || user?.role === "researcher" || user?.role === "examiner";

  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [mriImages, setMriImages] = useState<MRIImage[]>([]);

  const [patientId, setPatientId] = useState("");
  const [imageId, setImageId] = useState("");

  const [originalUrl, setOriginalUrl] = useState("");
  const [result, setResult] =
    useState<MRI2DPreprocessingResponse | null>(null);

  const [previewPayload, setPreviewPayload] =
    useState<MRI2DPreprocessingPayload | null>(null);

  const [preprocessingHistory, setPreprocessingHistory] =
    useState<MRIImage[]>([]);

  const [loadingHistory, setLoadingHistory] = useState(false);
  const [savingResult, setSavingResult] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const [loadingPatients, setLoadingPatients] = useState(true);
  const [loadingImages, setLoadingImages] = useState(false);
  const [loadingOriginal, setLoadingOriginal] = useState(false);
  const [processing, setProcessing] = useState(false);

  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const [profile, setProfile] =
    useState<PreprocessingProfile>("research");

  const [normalization, setNormalization] =
    useState<NormalizationMethod>("none");

  const [contrast, setContrast] =
    useState<ContrastMethod>("none");

  const [denoise, setDenoise] =
    useState<DenoiseMethod>("none");

  const [grayscale, setGrayscale] = useState(false);
  const [resizeEnabled, setResizeEnabled] = useState(false);

  const [resizeWidth, setResizeWidth] = useState(512);
  const [resizeHeight, setResizeHeight] = useState(512);
  const [kernelSize, setKernelSize] = useState(5);

  const selectedMRI = useMemo(
    () => mriImages.find((item) => item.id === imageId) ?? null,
    [mriImages, imageId],
  );

  const isResearchProfile = profile === "research";

  // Load patients.
  useEffect(() => {
    let active = true;

    async function loadPatients() {
      setLoadingPatients(true);
      setError("");

      try {
        const data = await getPatients();

        if (active) {
          setPatients(data);
          setPatientId((current) =>
            data.some((patient) => patient.id === current)
              ? current
              : data[0]?.id ?? "",
          );
        }
      } catch (err) {
        if (active) {
          setError(
            getErrorMessage(
              err,
              "Gagal memuat daftar pasien.",
            ),
          );
        }
      } finally {
        if (active) {
          setLoadingPatients(false);
        }
      }
    }

    void loadPatients();

    return () => {
      active = false;
    };
  }, []);

  // Load MRI images for selected patient.
  useEffect(() => {
    let active = true;

    setMriImages([]);
    setImageId("");
    setResult(null);
    setPreviewPayload(null);
    setPreprocessingHistory([]);
    setOriginalUrl("");

    if (!patientId) {
      setLoadingImages(false);

      return () => {
        active = false;
      };
    }

    async function loadImages() {
      setLoadingImages(true);
      setError("");

      try {
        const data = await getPatientMRI(patientId);

        if (active) {
          setMriImages(data);
          setImageId((current) =>
            data.some((image) => image.id === current)
              ? current
              : data[0]?.id ?? "",
          );
        }
      } catch (err) {
        if (active) {
          setError(
            getErrorMessage(
              err,
              "Gagal memuat MRI pasien.",
            ),
          );
        }
      } finally {
        if (active) {
          setLoadingImages(false);
        }
      }
    }

    void loadImages();

    return () => {
      active = false;
    };
  }, [patientId]);

  // Load original MRI as a temporary browser object URL.
  useEffect(() => {
    let active = true;
    let objectUrl = "";

    setOriginalUrl("");
    setResult(null);
    setPreviewPayload(null);
    setPreprocessingHistory([]);

    if (!imageId) {
      setLoadingOriginal(false);

      return () => {
        active = false;
      };
    }

    async function loadOriginal() {
      setLoadingOriginal(true);
      setError("");

      try {
        const blob = await getMRIImageBlob(imageId);

        if (!active) return;

        objectUrl = URL.createObjectURL(blob);
        setOriginalUrl(objectUrl);
      } catch (err) {
        if (active) {
          setError(
            getErrorMessage(
              err,
              "Gagal membuka preview MRI asli.",
            ),
          );
        }
      } finally {
        if (active) {
          setLoadingOriginal(false);
        }
      }
    }

    void loadOriginal();

    return () => {
      active = false;

      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [imageId]);

  useEffect(() => {
    let active = true;

    if (!imageId) {
      setPreprocessingHistory([]);
      setLoadingHistory(false);
      return () => {
        active = false;
      };
    }

    async function loadHistory() {
      setLoadingHistory(true);
      try {
        const records = await getMRI2DPreprocessingHistory(imageId);
        if (active) setPreprocessingHistory(records);
      } catch (err) {
        if (active) {
          setError(
            getErrorMessage(err, "Gagal memuat riwayat preprocessing."),
          );
        }
      } finally {
        if (active) setLoadingHistory(false);
      }
    }

    void loadHistory();
    return () => {
      active = false;
    };
  }, [imageId]);

  function changeProfile(next: PreprocessingProfile) {
    setProfile(next);
    setResult(null);
    setPreviewPayload(null);
    setMessage("");
    setError("");

    if (next !== "research") {
      setNormalization("none");
      setContrast("none");
      setDenoise("none");
      setGrayscale(false);
      setResizeEnabled(false);
    }
  }

  async function handlePreview() {
    if (!imageId) {
      setError("Pilih pasien dan gambar MRI terlebih dahulu.");
      return;
    }

    if (!originalUrl) {
      setError("Preview MRI asli belum selesai dimuat.");
      return;
    }

    if (
      resizeEnabled
      && (
        !Number.isInteger(resizeWidth)
        || !Number.isInteger(resizeHeight)
        || resizeWidth < 32
        || resizeWidth > 2048
        || resizeHeight < 32
        || resizeHeight > 2048
      )
    ) {
      setError(
        "Dimensi resize harus berupa bilangan bulat antara 32 dan 2048.",
      );
      return;
    }

    if (
      !Number.isInteger(kernelSize)
      || kernelSize < 3
      || kernelSize > 31
      || kernelSize % 2 === 0
    ) {
      setError(
        "Kernel denoising harus bilangan ganjil antara 3 dan 31.",
      );
      return;
    }

    const payload: MRI2DPreprocessingPayload = {
      profile,

      normalization: isResearchProfile
        ? normalization
        : "none",

      contrast: isResearchProfile
        ? contrast
        : "none",

      denoise: isResearchProfile
        ? denoise
        : "none",

      grayscale: isResearchProfile
        ? grayscale
        : false,

      resize_width: (
        isResearchProfile && resizeEnabled
      )
        ? resizeWidth
        : null,

      resize_height: (
        isResearchProfile && resizeEnabled
      )
        ? resizeHeight
        : null,

      denoise_kernel_size: kernelSize,
    };

    setProcessing(true);
    setError("");
    setMessage("");

    try {
      const response =
        await createMRI2DPreprocessingPreview(
          imageId,
          payload,
        );

      setResult(response);
      setPreviewPayload(payload);

      setMessage(
        "Preview preprocessing berhasil dibuat. MRI asli tetap aman; simpan hasil untuk membuat MRI turunan.",
      );
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Gagal membuat preview preprocessing.",
        ),
      );

      setResult(null);
    } finally {
      setProcessing(false);
    }
  }

  async function handleSaveProcessedMRI() {
    if (!imageId || !result || !previewPayload) {
      setError("Buat preview preprocessing terlebih dahulu sebelum menyimpan.");
      return;
    }

    if (result.image_id !== imageId) {
      setError("Preview tidak sesuai dengan MRI yang sedang dipilih. Buat preview ulang.");
      return;
    }

    setSavingResult(true);
    setError("");
    setMessage("");

    try {
      const saved = await saveMRI2DPreprocessing(imageId, previewPayload);
      const [updatedImages, history] = await Promise.all([
        getPatientMRI(patientId),
        getMRI2DPreprocessingHistory(imageId),
      ]);

      setMriImages(updatedImages);
      setPreprocessingHistory(history);
      setMessage(
        `Hasil preprocessing berhasil disimpan sebagai MRI baru (${saved.original_filename || saved.id}). MRI sumber tidak diubah. Pilih hasil baru dari dropdown untuk menjalankan inference.`,
      );
    } catch (err) {
      setError(
        getErrorMessage(err, "Gagal menyimpan hasil preprocessing."),
      );
    } finally {
      setSavingResult(false);
    }
  }

  async function handleDeleteProcessedMRI(record: MRIImage) {
    if (!canManagePreprocessing || deletingId) return;

    const confirmed = window.confirm(
      "Hapus hasil preprocessing ini? MRI sumber tidak akan ikut dihapus. Penghapusan ditolak jika hasil ini masih digunakan oleh segmentasi, evaluasi, snapshot dataset, atau MRI turunan lain.",
    );
    if (!confirmed) return;

    setDeletingId(record.id);
    setError("");
    setMessage("");

    try {
      const response = await deleteMRI2DPreprocessing(record.id);
      setPreprocessingHistory((current) => current.filter((item) => item.id !== record.id));
      setMriImages((current) => current.filter((item) => item.id !== record.id));
      setMessage(
        response.storage_cleanup_warning
          ? "Record preprocessing dihapus, tetapi objek storage perlu dibersihkan manual."
          : "Hasil preprocessing berhasil dihapus. MRI sumber tetap aman.",
      );
    } catch (err) {
      setError(getErrorMessage(err, "Gagal menghapus hasil preprocessing."));
    } finally {
      setDeletingId(null);
    }
  }

  function resetConfiguration() {
    setProfile("research");
    setNormalization("none");
    setContrast("none");
    setDenoise("none");
    setGrayscale(false);
    setResizeEnabled(false);
    setResizeWidth(512);
    setResizeHeight(512);
    setKernelSize(5);
    setResult(null);
    setPreviewPayload(null);
    setError("");
    setMessage("");
  }

  const processedUrl = result
    ? `data:image/png;base64,${result.preview_image_base64}`
    : "";

  return (
    <>
      <div className="page-heading">
        <div>
          <span className="eyebrow">
            WORKSPACE / STAGE 24
          </span>

          <h1>MRI 2D Preprocessing</h1>

          <p>
            Periksa dan bandingkan pemrosesan citra MRI 2D
            tanpa mengubah file sumber atau pipeline inferensi model.
          </p>
        </div>
      </div>

      {error && (
        <div
          className="preprocess-alert preprocess-error"
          role="alert"
        >
          {error}
        </div>
      )}

      {message && (
        <div
          className="preprocess-alert preprocess-success"
          role="status"
        >
          {message}
        </div>
      )}

      <section className="panel preprocess-source-panel">
        <div className="panel-heading">
          <div>
            <h2>Source MRI</h2>
            <p>
              Pilih pasien dan satu gambar MRI yang sudah tersimpan.
            </p>
          </div>

          <span className="status-pill status-neutral">
            READ ONLY
          </span>
        </div>

        <div className="preprocess-select-grid">
          <label className="form-field">
            <span>Patient</span>

            <select
              value={patientId}
              onChange={(event) => {
                setPatientId(event.target.value);
              }}
              disabled={loadingPatients}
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
                  {
                    patient.patient_code
                    || patient.subject_label
                    || patient.full_name
                    || patient.name
                    || patient.id
                  }
                </option>
              ))}
            </select>
          </label>

          <label className="form-field">
            <span>MRI image / slice</span>

            <select
              value={imageId}
              onChange={(event) => {
                setImageId(event.target.value);
              }}
              disabled={!patientId || loadingImages}
            >
              <option value="">
                {loadingImages
                  ? "Loading MRI images..."
                  : "Select MRI image"}
              </option>

              {mriImages.map((image) => (
                <option
                  key={image.id}
                  value={image.id}
                >
                  Slice {image.slice_number ?? "—"}
                  {" · "}
                  {image.original_filename || image.file_name || image.id}
                </option>
              ))}
            </select>
          </label>
        </div>

        {selectedMRI && (
          <div className="preprocess-file-meta">
            <span>
              <strong>File:</strong>{" "}
              {selectedMRI.original_filename
                || selectedMRI.file_name
                || selectedMRI.id}
            </span>

            <span>
              <strong>Dimensions:</strong>{" "}
              {selectedMRI.width && selectedMRI.height
                ? `${selectedMRI.width} × ${selectedMRI.height}`
                : "Read from image"}
            </span>

            <span>
              <strong>Slice:</strong>{" "}
              {selectedMRI.slice_number ?? "—"}
            </span>
          </div>
        )}
      </section>

      <div className="two-column-layout preprocess-layout">
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Preprocessing configuration</h2>
              <p>
                Pilih profil model atau preview eksperimen terpisah.
              </p>
            </div>

            <SlidersHorizontal size={18} />
          </div>

          <label className="form-field">
            <span>Processing profile</span>

            <select
              value={profile}
              onChange={(event) => {
                changeProfile(
                  event.target.value as PreprocessingProfile,
                );
              }}
            >
              <option value="research">
                Research / custom preview
              </option>

              <option value="attention_unet">
                Attention U-Net training pipeline
              </option>

              <option value="yolo11_seg">
                YOLO11-Seg / Ultralytics source preview
              </option>
            </select>
          </label>

          {isResearchProfile ? (
            <>
              <label className="form-field">
                <span>Intensity normalization</span>

                <select
                  value={normalization}
                  onChange={(event) => {
                    setNormalization(
                      event.target.value as NormalizationMethod,
                    );
                    setResult(null);
                  }}
                >
                  <option value="none">None</option>
                  <option value="minmax">Min-Max normalization</option>
                  <option value="zscore">
                    Z-Score normalization (display mapping)
                  </option>
                  <option value="percentile">
                    Percentile normalization (1–99%)
                  </option>
                </select>
              </label>

              <label className="form-field">
                <span>Contrast enhancement</span>

                <select
                  value={contrast}
                  onChange={(event) => {
                    setContrast(
                      event.target.value as ContrastMethod,
                    );
                    setResult(null);
                  }}
                >
                  <option value="none">None</option>
                  <option value="clahe">CLAHE</option>
                </select>
              </label>

              <label className="form-field">
                <span>Noise reduction</span>

                <select
                  value={denoise}
                  onChange={(event) => {
                    setDenoise(
                      event.target.value as DenoiseMethod,
                    );
                    setResult(null);
                  }}
                >
                  <option value="none">None</option>
                  <option value="gaussian">Gaussian blur</option>
                  <option value="median">Median filter</option>
                </select>
              </label>

              {denoise !== "none" && (
                <label className="form-field">
                  <span>Denoising kernel size</span>

                  <select
                    value={kernelSize}
                    onChange={(event) => {
                      setKernelSize(Number(event.target.value));
                      setResult(null);
                    }}
                  >
                    {[3, 5, 7, 9, 11, 13, 15].map((size) => (
                      <option key={size} value={size}>
                        {size} × {size}
                      </option>
                    ))}
                  </select>
                </label>
              )}

              <label className="preprocess-checkbox">
                <input
                  type="checkbox"
                  checked={grayscale}
                  onChange={(event) => {
                    setGrayscale(event.target.checked);
                    setResult(null);
                  }}
                />

                <span>
                  <strong>Convert to grayscale</strong>
                  <small>
                    Ubah citra menjadi intensitas grayscale.
                  </small>
                </span>
              </label>

              <label className="preprocess-checkbox">
                <input
                  type="checkbox"
                  checked={resizeEnabled}
                  onChange={(event) => {
                    setResizeEnabled(event.target.checked);
                    setResult(null);
                  }}
                />

                <span>
                  <strong>Resize image</strong>
                  <small>
                    Aktifkan resize untuk eksperimen preprocessing.
                  </small>
                </span>
              </label>

              {resizeEnabled && (
                <div className="preprocess-resize-grid">
                  <label className="form-field">
                    <span>Width</span>

                    <input
                      type="number"
                      min={32}
                      max={2048}
                      value={resizeWidth}
                      onChange={(event) => {
                        setResizeWidth(Number(event.target.value));
                        setResult(null);
                      }}
                    />
                  </label>

                  <label className="form-field">
                    <span>Height</span>

                    <input
                      type="number"
                      min={32}
                      max={2048}
                      value={resizeHeight}
                      onChange={(event) => {
                        setResizeHeight(Number(event.target.value));
                        setResult(null);
                      }}
                    />
                  </label>
                </div>
              )}
            </>
          ) : (
            <div className="preprocess-info">
              <ShieldCheck size={19} />

              <p>
                {profile === "attention_unet"
                  ? "Preview mengikuti pipeline Attention U-Net: RGB, resize 512 × 512, float32, dan normalisasi /255."
                  : "Preview menampilkan citra RGB sumber. Resize, letterbox, dan normalisasi YOLO tetap dikelola oleh Ultralytics saat inferensi."}
              </p>
            </div>
          )}

          <div className="preprocess-actions">
            <button
              type="button"
              className="primary-button"
              onClick={handlePreview}
              disabled={
                !imageId
                || !originalUrl
                || processing
                || loadingOriginal
              }
            >
              {processing ? (
                <>
                  <RefreshCw className="spin" size={17} />
                  Processing...
                </>
              ) : (
                <>
                  <Activity size={17} />
                  Generate preview
                </>
              )}
            </button>

            <button
              type="button"
              className="primary-button"
              onClick={() => void handleSaveProcessedMRI()}
              disabled={!result || !previewPayload || processing || savingResult}
            >
              {savingResult ? "Saving..." : "Save processed MRI"}
            </button>

            <button
              type="button"
              className="secondary-button"
              onClick={resetConfiguration}
              disabled={processing || savingResult}
            >
              Reset
            </button>
          </div>
        </section>

        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Processing preview</h2>
              <p>
                Perbandingan citra asli dan hasil preview preprocessing.
              </p>
            </div>

            <ImageIcon size={18} />
          </div>

          <div className="preprocess-image-grid">
            <div className="preprocess-image-card">
              <strong>Original MRI</strong>

              {originalUrl ? (
                <img
                  src={originalUrl}
                  alt="Original MRI"
                />
              ) : (
                <div className="preprocess-image-empty">
                  {loadingOriginal
                    ? "Loading image..."
                    : "Select an MRI image"}
                </div>
              )}
            </div>

            <div className="preprocess-image-card">
              <strong>Processed preview</strong>

              {processedUrl ? (
                <img
                  src={processedUrl}
                  alt="Processed MRI preview"
                />
              ) : (
                <div className="preprocess-image-empty">
                  {processing
                    ? "Processing..."
                    : "Preview not generated"}
                </div>
              )}
            </div>
          </div>

          {result && (
            <>
              <div className="preprocess-metadata-grid">
                <div>
                  <span>Original size</span>
                  <strong>
                    {result.metadata.original_width}
                    {" × "}
                    {result.metadata.original_height}
                  </strong>
                </div>

                <div>
                  <span>Preview size</span>
                  <strong>
                    {result.metadata.processed_width}
                    {" × "}
                    {result.metadata.processed_height}
                  </strong>
                </div>

                <div>
                  <span>Channels</span>
                  <strong>{result.metadata.channels}</strong>
                </div>

                <div>
                  <span>Data display</span>
                  <strong>{result.metadata.dtype}</strong>
                </div>
              </div>

              <div className="preprocess-operations">
                <strong>Applied operations</strong>

                <div>
                  {result.metadata.operations.map((operation) => (
                    <span key={operation}>
                      {operation}
                    </span>
                  ))}
                </div>

                <p>{result.metadata.note}</p>
              </div>
            </>
          )}

          <div className="mt-5 border-t border-slate-200 pt-4">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h3 className="font-semibold text-slate-900">Saved preprocessing results</h3>
                <p className="mt-1 text-xs text-slate-500">
                  MRI turunan tersimpan sebagai record baru dan dapat dipilih untuk inference.
                </p>
              </div>
              <span className="text-xs text-slate-500">
                {loadingHistory ? "Loading..." : `${preprocessingHistory.length} result(s)`}
              </span>
            </div>

            {preprocessingHistory.length > 0 ? (
              <div className="mt-3 space-y-2">
                {preprocessingHistory.map((record) => (
                  <div key={record.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 p-3">
                    <div className="min-w-0">
                      <p className="break-all text-sm font-medium text-slate-800">
                        {record.original_filename || record.id}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        {record.width && record.height ? `${record.width} × ${record.height}` : "Dimensions unavailable"}
                        {" · "}
                        {String(record.preprocessing_profile || "preprocessed")}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        className="secondary-button"
                        onClick={() => setImageId(record.id)}
                      >
                        Select for inference
                      </button>
                      {canManagePreprocessing && (
                        <button
                          type="button"
                          className="secondary-button"
                          onClick={() => void handleDeleteProcessedMRI(record)}
                          disabled={deletingId !== null}
                          title="Delete processed MRI"
                        >
                          {deletingId === record.id ? (
                            <RefreshCw className="spin" size={15} />
                          ) : (
                            <Trash2 size={15} />
                          )}
                          <span>Delete</span>
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="mt-3 text-sm text-slate-500">
                {loadingHistory ? "Memuat riwayat preprocessing..." : "Belum ada hasil preprocessing tersimpan untuk MRI sumber ini."}
              </p>
            )}
          </div>
        </section>
      </div>
    </>
  );
}
