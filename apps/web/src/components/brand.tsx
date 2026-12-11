import Image from "next/image";
import Link from "next/link";

export function Brand() {
  return <Link href="/" className="wordmark"><Image src="/icon.svg" width="32" height="32" alt="" />Cafe Finder</Link>;
}
