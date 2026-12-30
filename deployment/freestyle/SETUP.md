# Freestyle AI Worker Deployment

This directory contains the systemd unit and helper files for the dedicated
Freestyle VM worker. The Vercel FastAPI deployment is the API only; it must not
run the polling worker in its own process.

## Fixed project paths

The existing VM layout used by this project is:

- Repository: `/opt/brain-tumor-worker/repo`
- Virtual environment: `/opt/brain-tumor-worker/.venv`
- Worker environment: `/opt/brain-tumor-worker/worker.env`
- Persistent model files: `/opt/brain-tumor-worker/models`
- Hugging Face cache: `/opt/brain-tumor-worker/huggingface-cache`

Run commands as the `ubuntu` user unless a command explicitly uses `sudo`.

## 1. Update repository

```bash
cd /opt/brain-tumor-worker/repo
git status --short
git pull --ff-only
```

Do not overwrite local changes. If `git pull` refuses because the tree is dirty,
inspect and preserve those changes before proceeding.

## Network requirements

The VM needs outbound DNS and HTTPS (TCP 443) access to the Python package
index, Hugging Face, Neon, and Blomp. The worker polls Neon and does not need an
inbound public HTTP port for its job loop. Check the VM firewall/network policy
before assuming model downloads or storage/database connections can succeed.

## 2. Create worker environment

```bash
cp deployment/freestyle/worker.env.example /opt/brain-tumor-worker/worker.env
chmod 600 /opt/brain-tumor-worker/worker.env
nano /opt/brain-tumor-worker/worker.env
```

Set the real Neon `DATABASE_URL`, JWT secret, and Blomp credentials. Never put
these secrets in Git, frontend variables, or this example file. The two
Hugging Face repositories configured by default are public only if their
owners have made them public; if either is private, set `HF_TOKEN` in this
worker-only file.

Use `AI_MODEL_SOURCE=huggingface`, `AI_DEVICE=cpu`, and the persistent
`MODEL_DIR`/`HF_HOME` paths shown in the example. The API's Vercel environment
must separately contain `FREESTYLE_API_KEY`, `FREESTYLE_VM_ID`, and
`FREESTYLE_API_BASE_URL=https://api.freestyle.sh`.

## 3. Install dependencies and service

```bash
cd /opt/brain-tumor-worker/repo
bash deployment/freestyle/install-worker.sh
```

The script creates the virtual environment if absent, installs the worker
requirements, installs the systemd unit, enables it at boot, and starts it.
It stops before installing if it has to create the initial `worker.env`, so
that secrets can be entered first.

The unit runs `app.scripts.download_ai_models` before starting the worker. This
resolves both configured Hugging Face checkpoints into the persistent model
directory. The worker then loads models through the existing model manager.

## 4. Check service and logs

```bash
sudo systemctl status brain-tumor-worker.service
sudo journalctl -u brain-tumor-worker.service -n 200 --no-pager
sudo journalctl -u brain-tumor-worker.service -f
```

Check the worker heartbeat in Neon and verify that `provider=freestyle` and
that the heartbeat is fresh. A running systemd process alone does not prove
that it can connect to Neon or process a job.

## 5. Vercel API environment

Set these in the Vercel project hosting the FastAPI backend (Production and
any preview environment that should dispatch jobs):

```env
ENVIRONMENT=production
FRONTEND_URL=https://braintumor-segmentation-final.pages.dev
ALLOWED_ORIGINS=https://braintumor-segmentation-final.pages.dev
CLIENT_IP_SOURCE=vercel
TRUSTED_PROXY_HEADERS=true
INFERENCE_WORKER_ENABLED=false
FREESTYLE_API_BASE_URL=https://api.freestyle.sh
FREESTYLE_API_KEY=your_real_key_in_vercel_only
FREESTYLE_VM_ID=vm-39a0afeda7b945bc81db22ef011cc8c9
```

Also set the API's existing required variables: `DATABASE_URL`, `JWT_SECRET_KEY`,
Blomp configuration if the API handles MRI storage, and all other required
production settings. Do not put `HF_TOKEN` or model frameworks in Vercel; the
models run on the Freestyle VM.

Vercel documents `x-vercel-forwarded-for` as the public client IP header and
`x-vercel-id` as a request marker. The middleware uses these only when
`CLIENT_IP_SOURCE=vercel` and `TRUSTED_PROXY_HEADERS=true`. This assumes the
browser calls the Vercel API directly. If the API is later placed behind an
additional reverse proxy, revisit the trusted-proxy design rather than
trusting a client-supplied forwarding header.

## 6. Safe deployment order

1. Back up Neon or create a Neon branch.
2. Confirm no old Modal/Kaggle worker is still claiming jobs.
3. Review the Freestyle Alembic migration in the repository and inspect queued
   and running jobs before applying it. Do not blindly rewrite active jobs.
4. Deploy the API code and set Vercel environment variables.
5. Install/start the Freestyle systemd service.
6. Verify fresh worker heartbeat in Neon.
7. Submit one controlled MRI inference job and follow it through the database,
   worker logs, Blomp mask object, and frontend result.
8. Repeat for Attention U-Net, YOLO11-Seg, `both`, and `ensemble`.

## Operational limitations

- The VM must be running for systemd to poll Neon. This patch does not implement
  automatic idle pause or a scheduler to pause the VM after work.
- Vercel's API dispatch response means the VM is running/starting or a start
  request was accepted. It is not proof that inference completed.
- The current rate limiter is in-memory per API process. It is not a shared
  global rate limiter across Vercel serverless instances.
- `requirements-ai-worker.txt` must install successfully on the VM's Python
  version. If the pinned TensorFlow/PyTorch/torchvision wheels are unavailable
  or incompatible, resolve that dependency matrix before enabling production
  inference; do not alter model code to work around an installation failure.
