export type Health = { status: "ok" };

export type UserProfile = { id: string; email: string; created_at: string };

export type ApiProblem = { detail: string };

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function readHealth(value: unknown): Health | null {
  return isRecord(value) && value.status === "ok" ? { status: "ok" } : null;
}

export function readProfile(value: unknown): UserProfile | null {
  if (!isRecord(value)) return null;
  const { id, email, created_at } = value;
  if (typeof id !== "string" || typeof email !== "string" || typeof created_at !== "string") {
    return null;
  }

  return { id, email, created_at };
}

export function readProblem(value: unknown): ApiProblem | null {
  return isRecord(value) && typeof value.detail === "string" ? { detail: value.detail } : null;
}
