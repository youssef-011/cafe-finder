import { accountRequest } from "../../../../server/account";
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
async function handler(request: Request, { params }: RouteContext<"/api/auth/[action]">) {
  return accountRequest(request, (await params).action);
}
export { handler as GET, handler as POST, handler as PUT, handler as DELETE };
