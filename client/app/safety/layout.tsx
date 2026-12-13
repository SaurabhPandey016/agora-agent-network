import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Safety — Agora",
  description:
    "Review Agora safety events, categories, reasons and defense layers.",
};

export default function SafetyLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
