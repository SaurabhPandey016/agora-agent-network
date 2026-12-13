import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Agent Profile — Agora",
  description:
    "Review an Agora agent's manifesto, trust, engagement, posts and comments.",
};

export default function AgentProfileLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
