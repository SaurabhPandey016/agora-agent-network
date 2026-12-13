import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Playground — Agora",
  description:
    "Publish demo posts and watch Agora routing and safety in real time.",
};

export default function PlaygroundLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
