// The default follows the visible app's origin, including embedded previews.
// Next.js forwards /api to the local backend.
export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE ?? "").replace(/\/$/, "");
export const CONNECTION_ERROR = "The demo service is not responding. Start the app with npm run dev, then click Retry connection.";

export async function apiFetch(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...init, signal: init?.signal ?? AbortSignal.timeout(10000) });
  } catch {
    throw new Error(CONNECTION_ERROR);
  }
  if (response.status >= 500) throw new Error(CONNECTION_ERROR);
  return response;
}
