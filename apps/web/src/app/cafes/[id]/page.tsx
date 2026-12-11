import { notFound } from "next/navigation";
import { cafeId } from "../../../api/detail";
import { Detail } from "../../../features/detail/detail";

export default async function CafePage({ params }: PageProps<"/cafes/[id]">) {
  const { id } = await params;
  if (!cafeId.test(id)) notFound();
  return <Detail key={id} id={id} />;
}
