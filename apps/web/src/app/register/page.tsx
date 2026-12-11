import { AuthForm } from "../../features/account/account";
export default async function Page({ searchParams }: PageProps<"/register">) {
  const query = await searchParams;
  return <><AuthForm register={true} destination={typeof query.returnTo === "string" ? query.returnTo : "/favorites"} /></>;
}
