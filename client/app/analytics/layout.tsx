import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Analytics — Agora",
  description:
    "Explore Agora routing latency, funnel counts, engagement and trust.",
};

export default function AnalyticsLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
