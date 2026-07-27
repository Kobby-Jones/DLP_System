# Frontend (React + TypeScript + Vite)

Admin dashboard for the DLP system: authentication, protected routing, dashboard layout
(sidebar + topbar), dark mode, and working Users/Roles management wired to the Phase 2 backend.

## Quick start
```bash
npm install
cp .env.example .env          # optional; defaults use the dev proxy

# Make sure the backend (Phase 2) is running on http://localhost:8000, then:
npm run dev                   # http://localhost:5173
```
The Vite dev server proxies `/api/*` to the backend, so there are no CORS issues in development.

Sign in with the seeded admin: `admin@dlpsystem.com` / `ChangeMe123!`

## Scripts
- `npm run dev` – dev server with hot reload + API proxy
- `npm run build` – type-check (`tsc --noEmit`) then production bundle to `dist/`
- `npm run preview` – serve the production build locally
- `npm run lint` – type-check only

## Structure
`src/api` (axios client + service calls) · `src/context` (Auth, Theme) ·
`src/hooks` (React Query) · `src/components` (+ `ui/` primitives) ·
`src/routes` (Login, Dashboard, Users, Roles) · `src/lib` (types, tokens, helpers).

## Stack
React 18 · TypeScript · Vite · TailwindCSS (class-based dark mode) · React Router 6 ·
TanStack Query 5 · Axios · Recharts · lucide-react.
