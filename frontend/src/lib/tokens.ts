// Small localStorage-backed token store. This is a real app (not a sandboxed
// Claude artifact), so localStorage is the appropriate place for tokens.
const ACCESS = "dlp.access_token";
const REFRESH = "dlp.refresh_token";

export const tokenStore = {
  get access() {
    return localStorage.getItem(ACCESS);
  },
  get refresh() {
    return localStorage.getItem(REFRESH);
  },
  set(access: string, refresh: string) {
    localStorage.setItem(ACCESS, access);
    localStorage.setItem(REFRESH, refresh);
  },
  clear() {
    localStorage.removeItem(ACCESS);
    localStorage.removeItem(REFRESH);
  },
};
