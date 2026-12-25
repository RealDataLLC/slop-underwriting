import { supabase } from "@/lib/supabase";

// Hit FastAPI directly to bypass Next.js proxy body size limits
const API_BASE = "http://127.0.0.1:8000";

/** Call the Python API as the signed-in user. */
export async function apiFetch(path: string, init: RequestInit = {}) {
  const { data } = await supabase.auth.getSession();
  const headers = new Headers(init.headers);
  if (data.session) {
    headers.set("Authorization", `Bearer ${data.session.access_token}`);
  }
  return fetch(`${API_BASE}${path}`, { ...init, headers });
}
