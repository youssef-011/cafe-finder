import { AuthForm } from "../../features/account/account";
export const metadata = { title: "Create an account", description: "Create an account to save cafés and write reviews.", robots: { index: false } };

export default async function Page({ searchParams }: PageProps<"/register">) {
  const query = await searchParams;
  return <><AuthForm register={true} destination={typeof query.returnTo === "string" ? query.returnTo : "/favorites"} /></>;
}
