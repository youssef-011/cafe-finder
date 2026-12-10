import type { ReactNode } from "react";

type NoticeProps = {
  kind: "neutral" | "success" | "warning" | "error";
  children: ReactNode;
};

export function Notice({ kind, children }: NoticeProps) {
  return <p className="notice" data-kind={kind}>{children}</p>;
}
