# BrainTumor-Segmentation

Research platform for 2D brain MRI tumor segmentation using FastAPI, React/Vite,
PostgreSQL, object storage, Attention U-Net, and YOLO11-Seg.

> This is a research and annotation platform, not a clinical diagnostic device.
> Model outputs require qualified human review and must not be used as the sole
> basis for medical decisions.

## Main components

- `backend/`: FastAPI API, database models/migrations, access control, storage,
  inference queue, and worker.
- `frontend/`: React + TypeScript + Vite user interface.
- `model-files/attention_unet/model.keras`: Attention U-Net checkpoint.
- `model-files/yolo11_seg/best.pt`: YOLO11-Seg checkpoint.
- `storage/`: local development storage only; production MRI and masks should
  use private object storage.

## Model label contract

| Application ID | Label |
|---:|---|
| 0 | Background |
| 1 | Glioma |
| 2 | Meningioma |
| 3 | Pituitary |

Attention U-Net expects RGB `512×512` input normalized to float32 `[0, 1]`
and returns four semantic classes.

YOLO11-Seg expects a segmentation checkpoint at `640` inference size. Its
native class IDs map to application IDs as follows: `0→1` Glioma, `1→2`
Meningioma, `2→3` Pituitary. The application composes a four-label semantic
mask while preserving per-instance metadata.

Do not run research preview preprocessing and then feed that transformed image
into the model unless the model's training preprocessing explicitly requires
it. Model-specific preprocessing is maintained separately.

## Roles

- `admin`: system administration and access to all workspaces.
- `researcher`: retains the existing researcher role and its owner-scoped data.
- `examiner`: public self-registration, active immediately, and isolated to
  the examiner's own patients, MRI, datasets, inference jobs, and results.
- `annotator`: read/annotate access only for assigned patients.
- `viewer`: read-only access for assigned patients.

The public registration endpoint never accepts a role from the client. It
always creates an active `examiner` account. Admin accounts must be created
through the bootstrap procedure or an administrator.

## Local development (Windows PowerShell)

1. Copy `backend/.env.example` to `backend/.env`.
2. Set `DATABASE_URL` to a PostgreSQL database and create a strong random
   `JWT_SECRET_KEY` (at least 64 random characters for production).
3. For local storage set `MRI_STORAGE_BACKEND=local`.
4. The API/worker load checkpoints only from the fixed `model-files/` paths; no Hugging Face or Kaggle checkpoint fallback is used.
5. Activate your Python virtual environment and install:

   ```powershell
   cd backend
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   python -m alembic upgrade head
   python -m uvicorn app.main:app --reload
   ```

   Run the worker in a second terminal only if
   `INFERENCE_WORKER_ENABLED=false`:

   ```powershell
   cd backend
   .\.venv\Scripts\Activate.ps1
   python -m app.workers.inference_worker
   ```

6. In another terminal:

   ```powershell
   cd frontend
   npm ci
   Copy-Item .env.example .env
   npm run dev
   ```

   Set `VITE_API_BASE_URL` in `frontend/.env` to the API base URL, usually
   `http://127.0.0.1:8000/api`.

The full `backend/requirements.txt` includes both model frameworks and is the
convenient local-development installation. It is large. For cloud deployment,
use the split API/worker dependencies described below.

## Database migrations

Apply migrations from `backend/`:

```powershell
python -m alembic upgrade head
python -m alembic current
python -m alembic heads
```

The new `e8c4f2a91d60` migration adds `examiner` to the allowed user roles.
Back up PostgreSQL before applying migrations to an existing deployment.

## Tests and builds

Backend:

```powershell
cd backend
python -m pytest app/tests -v
```

Frontend:

```powershell
cd frontend
npm ci
npm run build
npm run lint
```

The source archive was syntax-compiled with Python during this update. Full
pytest and Vite build validation still need to be run in the project's normal
environment with the declared dependencies installed. Model loading requires
TensorFlow/Keras and Ultralytics/PyTorch; those runtimes were not available in
the audit environment.

## Cloud deployment shape

Use separate services:

1. Static frontend (for example, Cloudflare Pages).
2. Lightweight API container (`backend/Dockerfile`).
3. Dedicated AI worker container (`backend/Dockerfile.worker`).
4. PostgreSQL (for example, Neon).
5. Private object storage (for example, an S3-compatible provider).

Build both Dockerfiles from the repository root as the build context. The API
service must set `ENVIRONMENT=production` and
`INFERENCE_WORKER_ENABLED=false`. The worker service must use the same
`DATABASE_URL`, storage credentials, and model source/repository settings.
The API and worker communicate through the PostgreSQL inference-job table;
they do not require a shared local filesystem.

The worker container installs TensorFlow/Keras and PyTorch/Ultralytics and is
substantially heavier than the API container. Do not assume a free 512 MB web
service can run either model. Verify the target worker's RAM, CPU/GPU, disk,
execution limits, and billing requirements before deployment.

## Security and data handling

- Never commit `.env` files, JWT secrets, storage keys, database URLs, or HF
  tokens.
- Use private buckets and server-side object access; do not expose permanent
  public MRI URLs.
- Use HTTPS in production and exact CORS origins.
- Keep backups of PostgreSQL and object storage.
- Use de-identified research data where possible and obtain appropriate
  consent/authorization before uploading medical images.
- Do not put patient identifiers or PHI into logs, issue trackers, or public
  model repositories.
