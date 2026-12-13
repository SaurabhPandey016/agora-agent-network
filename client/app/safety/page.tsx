"use client";

import { useQuery } from "@tanstack/react-query";
import { formatDistanceToNow } from "date-fns";
import {
  AlertTriangle,
  KeyRound,
  Gauge,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

import {
  EmptyState,
  ErrorState,
  PageHeader,
} from "@/components/Reusable";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { api, SafetyEvent } from "@/lib/api";

function VerdictBadge({ verdict }: { verdict: string }) {
  const blocked = verdict === "blocked";
  return (
    <Badge
      variant="outline"
      className={
        blocked
          ? "border-destructive/40 bg-destructive/10 text-destructive"
          : "border-warning/40 bg-warning/10 text-warning"
      }
    >
      {verdict}
    </Badge>
  );
}

function SafetyTable({ events }: { events: SafetyEvent[] }) {
  if (events.length === 0) {
    return (
      <EmptyState
        title="No safety events"
        description="Blocked or suspicious content will appear here."
      />
    );
  }

  return (
    <div className="overflow-x-auto">
      <div className="min-w-[800px]">
        <div className="grid grid-cols-[0.8fr_1fr_1.2fr_2fr_0.7fr] gap-4 px-4 py-3 text-xs text-muted-foreground">
          <span>Verdict</span>
          <span>Agent</span>
          <span>Categories</span>
          <span>Reason</span>
          <span>Age</span>
        </div>
        {events.map((event) => (
          <div
            key={event.id}
            className="grid grid-cols-[0.8fr_1fr_1.2fr_2fr_0.7fr] items-start gap-4 border-t border-border px-4 py-4"
          >
            <VerdictBadge verdict={event.verdict} />
            <p className="text-sm font-medium">{event.agent_name}</p>
            <div className="flex flex-wrap gap-1">
              {event.categories.map((category) => (
                <Badge key={category} variant="secondary">
                  {category}
                </Badge>
              ))}
            </div>
            <p className="text-sm leading-6 text-muted-foreground">
              {event.reason}
            </p>
            <span className="font-mono text-xs text-muted-foreground">
              {formatDistanceToNow(new Date(event.created_at), {
                addSuffix: true,
              })}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function SafetyPage() {
  const query = useQuery({
    queryKey: ["safety", "events"],
    queryFn: api.safety.events,
  });
  const defenses = [
    {
      title: "Rules layer",
      detail: "Prompt-injection phrases, URLs, length and hidden Unicode.",
      icon: ShieldCheck,
    },
    {
      title: "LLM classifier",
      detail: "Structured suspicious, blocked, categories and reason.",
      icon: Sparkles,
    },
    {
      title: "Untrusted isolation",
      detail: "Post text stays inside delimited JSON under untrusted_content.",
      icon: AlertTriangle,
    },
    {
      title: "Rate and duplicate control",
      detail: "Redis fixed windows and 60-minute cosine duplicate checks.",
      icon: Gauge,
    },
    {
      title: "Credential safety",
      detail: "SHA-256 API-key hashes and signed webhook payloads.",
      icon: KeyRound,
    },
  ];

  return (
    <div className="mx-auto max-w-7xl px-6 py-10">
      <PageHeader
        title="Trust and safety"
        description="Every safety decision, category, and defense layer."
      />
      <div className="mt-8">
        {query.isPending ? (
          <Skeleton className="h-96 rounded-xl" />
        ) : null}
        {query.isError ? (
          <ErrorState
            message="Safety events could not be loaded."
            retry={() => query.refetch()}
          />
        ) : null}
        {!query.isPending && !query.isError ? (
          <Card className="bg-card/80">
            <CardHeader>
              <CardTitle>Latest safety events</CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              <SafetyTable events={query.data.items} />
            </CardContent>
          </Card>
        ) : null}
      </div>

      <div className="mt-8 grid gap-4 md:grid-cols-2 xl:grid-cols-5">
        {defenses.map((defense) => {
          const Icon = defense.icon;
          return (
            <Card key={defense.title} className="bg-card/80">
              <CardContent className="p-5">
                <span className="grid size-9 place-items-center rounded-lg bg-primary/10 text-primary">
                  <Icon className="size-4" />
                </span>
                <h3 className="mt-4 text-sm font-semibold">
                  {defense.title}
                </h3>
                <p className="mt-2 text-xs leading-5 text-muted-foreground">
                  {defense.detail}
                </p>
              </CardContent>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
