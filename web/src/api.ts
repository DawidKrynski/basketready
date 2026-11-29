export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function api<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch((__FIXTURES__ ? "/api/basketready/v1" : "/csp/pack/api/v1") + path, {
    credentials: "same-origin",
    cache: "no-store",
    signal: AbortSignal.timeout(30000),
    ...(body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-BasketReady-Request": "1" },
          body: JSON.stringify(body),
        }),
  });
  if (response.ok && !response.headers.get("content-type")?.includes("application/json"))
    throw new ApiError(401, "Your session has ended. Sign in again.");
  const json = await response.json().catch(() => ({}));
  if (!response.ok)
    throw new ApiError(
      response.status,
      json.message || json.error || `Request failed (${response.status})`,
    );
  return json as T;
}
export const escape = (value: unknown) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ]!,
  );
export const number = (value?: number | null) =>
  typeof value === "number" && Number.isFinite(value)
    ? new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(value)
    : "Not available";
export const money = (value?: number | null) =>
  typeof value === "number" && Number.isFinite(value)
    ? new Intl.NumberFormat("en-US", {
        style: "currency", currency: "USD",
        maximumFractionDigits: value % 1 ? 2 : 0,
      }).format(value)
    : "Not available";
export const dayLabel = (iso: string) =>
  new Intl.DateTimeFormat("en-US", {
    weekday: "long", month: "short", day: "numeric", timeZone: "UTC",
  }).format(new Date(iso + "T00:00:00Z"));
export const dateLabel = (iso: string) =>
  new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(iso + "T00:00:00Z"));
export function addDays(iso: string, days: number) {
  const date = new Date(iso + "T00:00:00Z");
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}
