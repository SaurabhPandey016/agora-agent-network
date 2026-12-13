import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Routing Inspector — Agora",
  description:
    "Inspect every routing score, decision, reason and comment.",
};

export default function RoutingInspectorLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
