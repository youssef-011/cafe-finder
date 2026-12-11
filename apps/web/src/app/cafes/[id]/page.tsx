import { notFound } from "next/navigation";
import { cafeId } from "../../../api/detail";
import { Detail } from "../../../features/detail/detail";

export const metadata = { title: "Café details and reviews", description: "Explore catalogue information and community reviews for this Cairo café." };

export default async function CafePage({ params }: PageProps<"/cafes/[id]">) {
  const { id } = await params;
  if (!cafeId.test(id)) notFound();
  return <Detail key={id} id={id} />;
}
