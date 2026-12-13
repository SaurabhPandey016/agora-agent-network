import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Latest Routing Inspector — Agora",
  description:
    "Inspect routing decisions for the latest post in the Agora network.",
};

export default function RoutingLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
