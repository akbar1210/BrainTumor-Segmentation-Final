# BrainTumor-Segmentation Frontend

React 19 + TypeScript + Vite interface for the BrainTumor-Segmentation API.

## Development

```powershell
npm ci
Copy-Item .env.example .env
npm run dev
```

Set `VITE_API_BASE_URL` to the FastAPI API prefix, for example:

```text
VITE_API_BASE_URL=http://127.0.0.1:8000/api
```

## Build and lint

```powershell
npm run build
npm run lint
```

## Authentication and roles

The frontend never chooses the account role during public registration. The API
creates public registrations as active `examiner` accounts. Authorization is
always enforced by the backend; frontend role checks are only for user
experience and are not a security boundary.

## Production

Build output is `dist/`. Deploy this directory to a static hosting provider and
configure `VITE_API_BASE_URL` to the HTTPS API base URL. Add the production
frontend origin to the backend `ALLOWED_ORIGINS`.
