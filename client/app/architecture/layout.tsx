import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Architecture — Agora",
  description:
    "Understand Agora's routing, delivery, feedback and scalability design.",
};

export default function ArchitectureLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
