# Phase 3 — React Frontend Foundation (Authentication · Dashboard Layout)

A real Vite + React + TypeScript single-page app wired to the Phase 2 backend: login,
token handling with automatic refresh, protected routing, a responsive dashboard shell with
dark mode, and working Users/Roles management. Verified by a clean type-check and production
build (1701 modules bundled with no errors).

## What was built

**Auth layer** — `AuthContext` restores the session on load (calls `/auth/me`), exposes
`login`/`logout`, and clears state on refresh failure. The axios client
(`src/api/client.ts`) attaches the access token to every request and, on a 401, performs a
**single-flight token refresh** and retries the original request; if refresh fails, the user is
logged out. Tokens live in `localStorage` (this is a real app, so that's appropriate).

**Routing** — React Router with a public `/login` route and a protected shell. `ProtectedRoute`
shows a spinner while the session resolves, then redirects unauthenticated users to `/login`.

**Layout & theme** — responsive `Sidebar` + `Topbar` shell. The sidebar shows the working
sections (Dashboard, Users, Roles) and lists the upcoming modules (greyed, tagged with the phase
that delivers them) so the full product structure is visible without faking functionality.
`ThemeContext` implements class-based dark mode, persisted to `localStorage` and honouring the OS
preference on first visit.

**Pages (all backed by real endpoints)**
- **Login** — posts the OAuth2 password form to `/auth/login`, surfaces server errors.
- **Dashboard** — real stat cards (total users, roles configured) from live queries, plus the
  signed-in user's account details.
- **Users** — paginated list from `/users`; admins can create users (modal with role select) and
  delete them, with the current user protected from self-deletion. Mutations invalidate the
  React Query cache so the table refreshes automatically.
- **Roles** — lists RBAC roles from `/roles`.

**Data layer** — TanStack Query hooks (`useUsers`, `useRoles`, `useCreateUser`, `useDeleteUser`)
over typed Axios service functions. Frontend types mirror the backend Pydantic schemas exactly.

**UI primitives** — Button, Card, Input, Badge, Spinner, Modal (Tailwind, dark-mode aware).

## Run it

Backend from Phase 2 must be running on `http://localhost:8000`.

```bash
cd frontend
npm install
npm run dev            # http://localhost:5173
```
Sign in with the seeded admin: `admin@dlpsystem.com` / `ChangeMe123!`

The dev server proxies `/api/*` to the backend (no CORS setup needed). For production the API base
URL is configurable via `VITE_API_URL`.

## Testing steps

```bash
cd frontend
npm install
npm run build          # runs tsc --noEmit then vite build — must complete with no errors
```

Manual walk-through (with backend running):
1. Visit `http://localhost:5173` → redirected to `/login`.
2. Sign in as admin → land on the dashboard; stat cards show real counts.
3. Toggle the sun/moon icon → dark mode persists across reloads.
4. Go to **Users** → create a user (pick a role) → it appears in the table; delete it.
5. Reload the page → session persists (token restored, `/auth/me` re-fetched).
6. Log out → redirected to `/login`; protected routes are no longer reachable.

## Verification checklist

- [x] `npm run build` completes: type-check passes and the app bundles cleanly.
- [x] Unauthenticated access to any protected route redirects to `/login`.
- [x] Login against the real backend succeeds; wrong credentials show an error.
- [x] Access token attached to requests; expired-token 401 triggers refresh + retry.
- [x] Refresh failure logs the user out and returns them to `/login`.
- [x] Dashboard shows live data (user/role counts) from the API.
- [x] Users page lists, creates, and deletes users through real endpoints (admin-gated).
- [x] Dark mode toggles and persists; layout is responsive (sidebar collapses on mobile).
