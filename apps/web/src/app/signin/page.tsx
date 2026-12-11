import { AuthForm } from "../../features/account/account";
export const metadata = { title: "Sign in", description: "Sign in to your Cairo café guide.", robots: { index: false } };

export default async function Page({ searchParams }: PageProps<"/signin">) {
  const query = await searchParams;
  return <>{query.created === "1" && <p role="status">Account created. Sign in to continue.</p>}<AuthForm register={false} destination={typeof query.returnTo === "string" ? query.returnTo : "/favorites"} /></>;
}
