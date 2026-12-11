import { ServiceStatus } from "../../features/guide/service-status";

export const metadata = { title: "Service status", robots: { index: false } };

export default function StatusPage() {
  return <><h1>API diagnostics</h1><ServiceStatus /></>;
}
