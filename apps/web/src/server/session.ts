import "server-only";
import { createHmac, timingSafeEqual } from "node:crypto";

const accessName = "__Host-cafe-access";
const refreshName = "__Secure-cafe-refresh";
const jwtPattern = /^[\w-]+\.[\w-]+\.[\w-]+$/u;

export function readAccess(request: Request): string | null {
  const cookies = request.headers.get("cookie")?.split(";") ?? [];
  const matching = cookies.map((cookie) => cookie.trim()).filter((cookie) => cookie.startsWith(`${accessName}=`));
  const value = matching[0]?.slice(accessName.length + 1);
  return matching.length === 1 && value && jwtPattern.test(value) ? value : null;
}

export function csrfFor(accessToken: string): string {
  return createHmac("sha256", accessToken).update("cafe-finder:csrf:v1").digest("hex");
}

export function permitsWrite(request: Request, origin: string | null, access: string | null): boolean {
  if (!origin || request.headers.get("origin") !== origin) return false;
  if (!access) return true;

  const supplied = request.headers.get("x-csrf-token");
  return Boolean(
    supplied && /^[0-9a-f]{64}$/u.test(supplied) &&
    timingSafeEqual(Buffer.from(supplied, "hex"), Buffer.from(csrfFor(access), "hex")),
  );
}

export function sessionCookieOptions(kind: "access" | "refresh", maxAge: number) {
  const isAccess = kind === "access";
  return {
    name: isAccess ? accessName : refreshName,
    path: isAccess ? "/" : "/api/auth/refresh",
    httpOnly: true,
    secure: true,
    sameSite: "lax" as const,
    maxAge,
  };
}
