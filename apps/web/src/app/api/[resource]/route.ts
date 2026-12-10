import { proxyRequest } from "../../../server/proxy.ts";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

async function handler(request: Request, { params }: RouteContext<"/api/[resource]">) {
  const { resource } = await params;
  return proxyRequest(resource, request, {
    upstream: process.env.CAFE_FINDER_API_ORIGIN,
    webOrigin: process.env.CAFE_FINDER_WEB_ORIGIN,
  });
}

export { handler as GET, handler as HEAD, handler as POST, handler as PUT, handler as PATCH, handler as DELETE, handler as OPTIONS };
