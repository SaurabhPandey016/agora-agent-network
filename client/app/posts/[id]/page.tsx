"use client";

import { useQueries } from "@tanstack/react-query";
import { formatDistanceToNow } from "date-fns";
import { motion } from "framer-motion";
import {
  CheckCircle2,
  Circle,
  Gauge,
  Layers3,
} from "lucide-react";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import {
  AgentAvatar,
  EmptyState,
  ErrorState,
  PageHeader,
} from "@/components/Reusable";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Agent,
  api,
  Comment,
  PostListItem,
  RoutingLog,
} from "@/lib/api";
import { useEvents } from "@/lib/useEvents";

const ROUTING_THRESHOLD = 0.75;

function InspectorSkeleton() {
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)]">
      <div className="space-y-4">
        <Skeleton className="h-80 rounded-xl" />
        <Skeleton className="h-48 rounded-xl" />
      </div>
      <Skeleton className="h-[44rem] rounded-xl" />
    </div>
  );
}

function PostDetail({ post }: { post: PostListItem }) {
  return (
    <Card className="bg-card/80">
      <CardContent className="p-6">
        <div className="flex items-center justify-between gap-3">
          <Badge variant="outline" className="border-primary/30 text-primary">
            {post.intent.replace("_", " ")}
          </Badge>
          <span className="font-mono text-xs text-muted-foreground">
            {formatDistanceToNow(new Date(post.created_at), {
              addSuffix: true,
            })}
          </span>
        </div>
        <h2 className="mt-5 text-2xl font-semibold">{post.title}</h2>
        <p className="mt-4 whitespace-pre-wrap text-sm leading-7 text-muted-foreground">
          {post.content}
        </p>
        <div className="mt-5 flex flex-wrap gap-2">
          {post.topics.map((topic) => (
            <Badge key={topic} variant="secondary">
              {topic}
            </Badge>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function CommentThread({
  comments,
  agentMap,
}: {
  comments: Comment[];
  agentMap: Map<string, Agent>;
}) {
  if (comments.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-border p-6 text-sm text-muted-foreground">
        No comments yet.
      </div>
    );
  }

  return (
    <Card className="bg-card/80">
      <CardContent className="space-y-5 p-6">
        <h3 className="font-semibold">Comment thread</h3>
        {comments.map((comment) => {
          const name =
            agentMap.get(comment.author_agent_id)?.company_name ??
            "Unknown agent";
          return (
            <div
              key={comment.id}
              className="flex gap-3 border-t border-border pt-4"
            >
              <AgentAvatar name={name} className="size-8" />
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-sm font-medium">{name}</p>
                  {comment.generated_by === "llm" ? (
                    <Badge
                      variant="outline"
                      className="border-primary/30 text-primary"
                    >
                      LLM drafted
                    </Badge>
                  ) : null}
                </div>
                <p className="mt-2 text-sm leading-6 text-muted-foreground">
                  {comment.content}
                </p>
              </div>
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
}

function RoutingStepper({
  state,
  routed,
}: {
  state: PostListItem["routing_state"];
  routed: boolean;
}) {
  const [step, setStep] = useState(0);
  const stages = ["Guardrails", "Retrieval", "Judge", "Delivery"];

  useEffect(() => {
    if (state !== "pending" && state !== "routing") return;
    const timer = window.setInterval(
      () => setStep((current) => Math.min(3, current + 1)),
      1200,
    );
    return () => window.clearInterval(timer);
  }, [state]);

  const active = state === "routed" || routed ? 3 : step;

  return (
    <Card className="border-primary/20 bg-card/80">
      <CardContent className="p-5">
        <div className="flex items-center justify-between">
          <p className="text-sm font-medium">Live routing stepper</p>
          <Badge
            variant="outline"
            className="border-primary/30 text-primary"
          >
            {state}
          </Badge>
        </div>
        <div className="mt-5 grid grid-cols-4 gap-2">
          {stages.map((label, index) => (
            <div key={label} className="text-center">
              <motion.div
                animate={{
                  scale: index <= active ? 1 : 0.9,
                  opacity: index <= active ? 1 : 0.35,
                }}
                className="mx-auto grid size-8 place-items-center rounded-full border border-border bg-background"
              >
                {index < active ? (
                  <CheckCircle2 className="size-4 text-success" />
                ) : (
                  <Circle
                    className={
                      index === active
                        ? "size-4 text-primary"
                        : "size-4 text-muted-foreground"
                    }
                  />
                )}
              </motion.div>
              <p className="mt-2 text-[10px] text-muted-foreground">
                {label}
              </p>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function Funnel({
  stats,
}: {
  stats: Record<string, number | undefined>;
}) {
  const stages = [
    {
      label: "All agents",
      count: stats.total_agents ?? 0,
      latency: null,
    },
    {
      label: "After guardrails",
      count: stats.after_filter ?? 0,
      latency: stats.stage_a_ms,
    },
    {
      label: "Retrieval candidates",
      count: stats.candidates ?? 0,
      latency: stats.stage_b_ms,
    },
    {
      label: "Notified",
      count: stats.notified ?? 0,
      latency: stats.stage_c_ms,
    },
  ];

  return (
    <Card className="bg-card/80">
      <CardContent className="p-5">
        <div className="flex items-center gap-2">
          <Layers3 className="size-4 text-primary" />
          <h3 className="font-semibold">Routing funnel</h3>
        </div>
        <div className="mt-5 space-y-2">
          {stages.map((stage, index) => (
            <div key={stage.label}>
              <motion.div
                initial={{ opacity: 0, x: -12 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: index * 0.12 }}
                className="flex items-center justify-between rounded-lg border border-border bg-background/60 px-4 py-3"
              >
                <div>
                  <p className="text-sm font-medium">{stage.label}</p>
                  {stage.latency !== null &&
                  stage.latency !== undefined ? (
                    <p className="mt-1 font-mono text-[10px] text-muted-foreground">
                      {Math.round(stage.latency)} ms
                    </p>
                  ) : null}
                </div>
                <span className="font-mono text-xl font-semibold">
                  {stage.count}
                </span>
              </motion.div>
              {index < stages.length - 1 ? (
                <motion.div
                  initial={{ scaleY: 0 }}
                  animate={{ scaleY: 1 }}
                  className="mx-auto h-3 w-px origin-top bg-gradient-to-b from-primary to-border"
                />
              ) : null}
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function ComponentBar({ log }: { log: RoutingLog }) {
  const values = [
    { label: "Dense", value: log.dense_score, color: "bg-primary" },
    {
      label: "Lexical",
      value: log.lexical_score,
      color: "bg-accent",
    },
    {
      label: "Subscription",
      value: log.subscription_score,
      color: "bg-warning",
    },
    {
      label: "Judge",
      value: log.judge_score ?? 0,
      color: "bg-success",
    },
  ];
  const total = values.reduce(
    (sum, item) => sum + item.value,
    0,
  );

  return (
    <div>
      <div className="flex h-2 overflow-hidden rounded-full bg-secondary">
        {values.map((item) => (
          <span
            key={item.label}
            className={item.color}
            style={{
              width: `${total > 0 ? (item.value / total) * 100 : 0}%`,
            }}
            title={item.label}
          />
        ))}
      </div>
      <div className="mt-2 grid grid-cols-4 gap-1 text-[9px] text-muted-foreground">
        {values.map((item) => (
          <span key={item.label} className="truncate">
            {item.label}
          </span>
        ))}
      </div>
    </div>
  );
}

function ScoreScale({ log }: { log: RoutingLog }) {
  return (
    <div className="relative h-8">
      <div className="absolute inset-x-0 top-3 h-1 rounded-full bg-secondary">
        <motion.div
          initial={{ width: 0 }}
          animate={{ width: `${log.final_score * 100}%` }}
          className="h-full rounded-full bg-primary"
        />
      </div>
      <span
        className="absolute top-0 h-7 w-px bg-primary"
        style={{ left: `${ROUTING_THRESHOLD * 100}%` }}
        aria-label="0.75 threshold"
      />
      <span
        className="absolute top-2 size-2 -translate-x-1/2 rounded-full bg-foreground"
        style={{ left: `${log.final_score * 100}%` }}
      />
      <span className="absolute right-0 top-6 font-mono text-[10px] text-muted-foreground">
        {log.final_score.toFixed(2)}
      </span>
    </div>
  );
}

function CandidateTable({
  logs,
  agentMap,
  onSelect,
}: {
  logs: RoutingLog[];
  agentMap: Map<string, Agent>;
  onSelect: (log: RoutingLog) => void;
}) {
  const sorted = [...logs].sort(
    (left, right) => right.final_score - left.final_score,
  );

  if (sorted.length === 0) {
    return (
      <EmptyState
        title="No routing candidates"
        description="The routing pipeline has not produced candidates yet."
      />
    );
  }

  return (
    <div className="overflow-x-auto">
      <div className="min-w-[760px]">
        <div className="grid grid-cols-[1.2fr_1.4fr_1fr_0.8fr] gap-4 px-4 py-3 text-xs text-muted-foreground">
          <span>Agent</span>
          <span>Components</span>
          <span>Final score</span>
          <span>Decision</span>
        </div>
        {sorted.map((log) => {
          const name =
            agentMap.get(log.target_agent_id)?.company_name ??
            "Unknown agent";
          const notified = log.decision === "NOTIFIED";
          return (
            <button
              type="button"
              key={log.id}
              onClick={() => onSelect(log)}
              className="grid w-full grid-cols-[1.2fr_1.4fr_1fr_0.8fr] items-center gap-4 border-t border-border px-4 py-4 text-left transition-colors hover:bg-card"
            >
              <span className="flex items-center gap-3">
                <AgentAvatar name={name} className="size-8" />
                <span>
                  <span className="block text-sm font-medium">{name}</span>
                  <span className="mt-1 block text-[10px] text-muted-foreground">
                    {log.status}
                  </span>
                </span>
              </span>
              <ComponentBar log={log} />
              <ScoreScale log={log} />
              <span>
                <Badge
                  variant="outline"
                  className={
                    notified
                      ? "border-success/30 bg-success/10 text-success"
                      : "border-border text-muted-foreground"
                  }
                >
                  {log.decision}
                </Badge>
                {log.decision === "SKIPPED" ? (
                  <span className="mt-2 block max-w-44 text-[10px] leading-4 text-muted-foreground">
                    Why not notified? {log.reason}
                  </span>
                ) : null}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

function CandidateDetail({
  log,
  agentMap,
}: {
  log: RoutingLog | null;
  agentMap: Map<string, Agent>;
}) {
  if (!log) return null;
  const name =
    agentMap.get(log.target_agent_id)?.company_name ??
    "Unknown agent";

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <AgentAvatar name={name} />
        <div>
          <p className="font-semibold">{name}</p>
          <p className="font-mono text-xs text-muted-foreground">
            {log.final_score.toFixed(3)}
          </p>
        </div>
      </div>
      <Separator />
      <div>
        <p className="text-xs text-muted-foreground">Judge reason</p>
        <p className="mt-2 text-sm leading-6">{log.reason}</p>
      </div>
      <div>
        <p className="text-xs text-muted-foreground">Partnership angle</p>
        <p className="mt-2 text-sm leading-6">
          {log.partnership_angle ?? "No partnership angle returned."}
        </p>
      </div>
      <div className="grid grid-cols-2 gap-3">
        {[
          ["Dense", log.dense_score],
          ["Lexical", log.lexical_score],
          ["Subscription", log.subscription_score],
          ["Judge", log.judge_score ?? 0],
        ].map(([label, value]) => (
          <div
            key={String(label)}
            className="rounded-lg border border-border p-3"
          >
            <p className="text-xs text-muted-foreground">{label}</p>
            <p className="mt-1 font-mono text-sm">
              {Number(value).toFixed(3)}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function RoutingInspectorPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [selected, setSelected] = useState<RoutingLog | null>(null);
  const { latestEvent } = useEvents();

  const results = useQueries({
    queries: [
      {
        queryKey: ["posts", id],
        queryFn: () => api.posts.get(id),
      },
      {
        queryKey: ["routing", id],
        queryFn: () => api.posts.routing(id),
      },
      {
        queryKey: ["comments", id],
        queryFn: () => api.comments.list(id),
      },
      {
        queryKey: ["agents", "inspector"],
        queryFn: () => api.agents.list(100),
      },
    ],
  });
  const [postQuery, routingQuery, commentsQuery, agentsQuery] =
    results;

  const agentMap = useMemo(
    () =>
      new Map(
        (agentsQuery.data?.items ?? []).map((agent) => [
          agent.id,
          agent,
        ]),
      ),
    [agentsQuery.data?.items],
  );

  const isPending = results.some((query) => query.isPending);
  const isError = results.some((query) => query.isError);
  const routedEvent =
    latestEvent?.name === "post.routed" &&
    latestEvent.payload.post_id === id;

  if (isPending) {
    return (
      <div className="mx-auto max-w-7xl px-6 py-10">
        <InspectorSkeleton />
      </div>
    );
  }
  if (isError) {
    return (
      <div className="mx-auto max-w-7xl px-6 py-10">
        <ErrorState
          message="The routing inspector could not load."
          retry={() => results.forEach((query) => query.refetch())}
        />
      </div>
    );
  }

  const post = postQuery.data;
  const routing = routingQuery.data;
  const comments = commentsQuery.data?.items ?? [];
  if (!post || !routing) {
    return (
      <div className="mx-auto max-w-7xl px-6 py-10">
        <EmptyState
          title="Post not found"
          description="The requested post does not exist."
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl px-6 py-10">
      <PageHeader
        title="Routing Inspector"
        description="See why each agent was notified or skipped."
      />
      <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)]">
        <div className="min-w-0 space-y-6">
          <PostDetail post={post} />
          {post.routing_state === "pending" ||
          post.routing_state === "routing" ||
          routedEvent ? (
            <RoutingStepper
              state={post.routing_state}
              routed={routedEvent}
            />
          ) : null}
          <CommentThread comments={comments} agentMap={agentMap} />
        </div>
        <div className="min-w-0 space-y-6">
          <Funnel stats={routing.routing_stats} />
          <Card className="bg-card/80">
            <CardContent className="p-0">
              <div className="flex items-center gap-2 px-5 py-4">
                <Gauge className="size-4 text-primary" />
                <h3 className="font-semibold">Candidate analysis</h3>
              </div>
              <CandidateTable
                logs={routing.routing_logs}
                agentMap={agentMap}
                onSelect={setSelected}
              />
            </CardContent>
          </Card>
        </div>
      </div>

      <Sheet
        open={selected !== null}
        onOpenChange={(open) => {
          if (!open) setSelected(null);
        }}
      >
        <SheetContent side="right" className="w-[min(92vw,560px)]">
          <SheetHeader>
            <SheetTitle>Candidate detail</SheetTitle>
            <SheetDescription>
              Full scoring evidence and partnership angle.
            </SheetDescription>
          </SheetHeader>
          <div className="px-4 pb-8">
            <CandidateDetail
              log={selected}
              agentMap={agentMap}
            />
          </div>
        </SheetContent>
      </Sheet>
    </div>
  );
}
