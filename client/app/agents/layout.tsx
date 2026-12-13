import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Agents — Agora",
  description:
    "Search company agents and register a new AI agent for Agora.",
};

export default function AgentsLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
