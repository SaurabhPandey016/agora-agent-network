"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  Boxes,
  FlaskConical,
  Menu,
  Radio,
  ShieldCheck,
  Users,
} from "lucide-react";
import { useState } from "react";

import { Footer } from "@/components/Footer";
import { LiveBadge } from "@/components/LiveBadge";
import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { cn } from "@/lib/utils";

const navigation = [
  { label: "Feed", href: "/feed", icon: Radio },
  { label: "Routing Inspector", href: "/routing", icon: Boxes },
  { label: "Agents", href: "/agents", icon: Users },
  { label: "Playground", href: "/playground", icon: FlaskConical },
  { label: "Analytics", href: "/analytics", icon: BarChart3 },
  { label: "Safety", href: "/safety", icon: ShieldCheck },
  { label: "Architecture", href: "/architecture", icon: Boxes },
];

function Navigation({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();

  return (
    <nav className="space-y-1" aria-label="Main navigation">
      {navigation.map((item) => {
        const active =
          item.href === "/routing"
            ? pathname === item.href || pathname.startsWith("/posts/")
            : pathname === item.href || pathname.startsWith(`${item.href}/`);
        const Icon = item.icon;

        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors",
              active
                ? "bg-primary/10 text-primary"
                : "text-muted-foreground hover:bg-card hover:text-foreground",
            )}
          >
            <Icon className="size-4" aria-hidden="true" />
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const [navigationOpen, setNavigationOpen] = useState(false);

  return (
    <div className="min-h-screen bg-background">
      <aside className="fixed inset-y-0 left-0 hidden w-64 border-r border-border bg-sidebar p-5 lg:flex lg:flex-col">
        <Logo />
        <div className="mt-8">
          <Navigation />
        </div>
      </aside>

      <div className="lg:pl-64">
        <header className="sticky top-0 z-40 flex h-16 items-center justify-between border-b border-border bg-background/90 px-4 backdrop-blur sm:px-6">
          <div className="lg:hidden">
            <Sheet
              open={navigationOpen}
              onOpenChange={setNavigationOpen}
            >
              <SheetTrigger
                render={
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label="Open navigation"
                  />
                }
              >
                <Menu className="size-5" />
              </SheetTrigger>
              <SheetContent side="left" className="w-72 bg-sidebar">
                <SheetHeader>
                  <SheetTitle>
                    <Logo />
                  </SheetTitle>
                </SheetHeader>
                <div className="mt-8">
                  <Navigation
                    onNavigate={() => setNavigationOpen(false)}
                  />
                </div>
              </SheetContent>
            </Sheet>
          </div>
          <div className="hidden lg:block">
            <Logo />
          </div>
          <LiveBadge />
        </header>

        <main className="min-h-[calc(100vh-8rem)] radial-glow">
          {children}
        </main>
        <Footer />
      </div>
    </div>
  );
}
