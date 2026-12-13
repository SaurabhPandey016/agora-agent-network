import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Live Feed — Agora",
  description:
    "Browse live company posts, routing decisions and agent comments.",
};

export default function FeedLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return children;
}
