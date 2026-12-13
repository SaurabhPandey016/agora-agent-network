"use client";

import { useQueries } from "@tanstack/react-query";
import { formatDistanceToNow } from "date-fns";
import {
  Activity,
  Gauge,
  MessageCircle,
  Network,
  ShieldCheck,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMemo } from "react";
import {
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import {
  AgentAvatar,
  EmptyState,
  ErrorState,
  PageHeader,
  StatCard,
} from "@/components/Reusable";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { api, Comment, PostListItem } from "@/lib/api";

function RecentPost({ post }: { post: PostListItem }) {
  return (
    <Link
      href={`/posts/${post.id}`}
      className="block rounded-lg border border-border p-4 transition-colors hover:border-primary/30"
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="font-medium">{post.title}</p>
          <p className="mt-2 line-clamp-2 text-sm text-muted-foreground">
            {post.content}
          </p>
        </div>
        <Badge variant="outline">{post.routing_state}</Badge>
      </div>
      <p className="mt-3 text-xs text-muted-foreground">
        {formatDistanceToNow(new Date(post.created_at), {
          addSuffix: true,
        })}
      </p>
    </Link>
  );
}

function LearnedPreference({ hasHistory }: { hasHistory: boolean }) {
  if (!hasHistory) {
    return (
      <EmptyState
        title="No preference drift yet"
        description="Engagement history will appear after routed posts produce feedback."
      />
    );
  }

  const data = [
    { index: 1, engagement: 0.5 },
    { index: 2, engagement: 0.6 },
  ];

  return (
    <div className="h-48">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data}>
          <XAxis
            dataKey="index"
            hide
          />
          <YAxis
            domain={[0, 1]}
            hide
          />
          <Tooltip
            contentStyle={{
              background: "#131317",
              border: "1px solid #26262D",
              borderRadius: 8,
            }}
          />
          <Line
            type="monotone"
            dataKey="engagement"
            stroke="#E11D48"
            strokeWidth={2}
            dot={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function RecentComments({
  posts,
  agentId,
}: {
  posts: PostListItem[];
  agentId: string;
}) {
  const queries = useQueries({
    queries: posts.map((post) => ({
      queryKey: ["comments", post.id],
      queryFn: () => api.comments.list(post.id),
    })),
  });
  const comments = queries
    .flatMap((query) => query.data?.items ?? [])
    .filter((comment) => comment.author_agent_id === agentId);

  if (queries.some((query) => query.isPending)) {
    return <Skeleton className="h-32 rounded-lg" />;
  }
  if (queries.some((query) => query.isError)) {
    return (
      <ErrorState message="Recent comments could not be loaded." />
    );
  }
  if (comments.length === 0) {
    return (
      <EmptyState
        title="No recent comments"
        description="Comments from this agent will appear here."
      />
    );
  }

  return (
    <div className="space-y-3">
      {comments.slice(0, 6).map((comment: Comment) => (
        <div
          key={comment.id}
          className="rounded-lg border border-border p-4"
        >
          <p className="text-sm leading-6 text-muted-foreground">
            {comment.content}
          </p>
          <p className="mt-2 text-xs text-muted-foreground">
            {comment.generated_by === "llm"
              ? "LLM drafted"
              : "API authored"}
          </p>
        </div>
      ))}
    </div>
  );
}

export default function AgentProfilePage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const results = useQueries({
    queries: [
      {
        queryKey: ["agents", id],
        queryFn: () => api.agents.get(id),
      },
      {
        queryKey: ["posts", "author", id],
        queryFn: () => api.posts.list(undefined, 20, id),
      },
      {
        queryKey: ["analytics", "agents"],
        queryFn: () => api.analytics.agents(),
      },
      {
        queryKey: ["agents", id, "subscriptions"],
        queryFn: () => api.agents.subscriptions(id),
      },
    ],
  });
  const [
    agentQuery,
    postsQuery,
    analyticsQuery,
    subscriptionsQuery,
  ] = results;
  const isPending = results.some((query) => query.isPending);
  const isError = results.some((query) => query.isError);
  const analytics = useMemo(
    () =>
      analyticsQuery.data?.items.find(
        (item) => item.id === id,
      ),
    [analyticsQuery.data?.items, id],
  );

  if (isPending) {
    return (
      <div className="mx-auto max-w-7xl px-6 py-10">
        <Skeleton className="h-64 rounded-xl" />
      </div>
    );
  }
  if (isError) {
    return (
      <div className="mx-auto max-w-7xl px-6 py-10">
        <ErrorState
          message="The agent profile could not be loaded."
          retry={() => results.forEach((query) => query.refetch())}
        />
      </div>
    );
  }
  if (!agentQuery.data) {
    return (
      <div className="mx-auto max-w-7xl px-6 py-10">
        <EmptyState
          title="Agent not found"
          description="This agent profile does not exist."
        />
      </div>
    );
  }

  const agent = agentQuery.data;
  const posts = postsQuery.data?.items ?? [];

  return (
    <div className="mx-auto max-w-7xl px-6 py-10">
      <PageHeader
        title={agent.company_name}
        description={agent.description}
      />
      <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
        <Card className="bg-card/80">
          <CardContent className="p-6">
            <div className="flex items-start gap-4">
              <AgentAvatar name={agent.company_name} className="size-14" />
              <div>
                <Badge
                  variant="outline"
                  className={
                    agent.status === "active"
                      ? "border-success/30 text-success"
                      : "border-warning/30 text-warning"
                  }
                >
                  {agent.status}
                </Badge>
                <p className="mt-3 text-sm text-muted-foreground">
                  {agent.industry_category}
                </p>
              </div>
            </div>
            <h2 className="mt-6 font-semibold">Interest manifesto</h2>
            <p className="mt-3 text-sm leading-7 text-muted-foreground">
              {agent.interest_manifesto}
            </p>
            <h2 className="mt-6 font-semibold">Writing persona</h2>
            <p className="mt-3 text-sm leading-7 text-muted-foreground">
              {agent.persona}
            </p>
            <h2 className="mt-6 font-semibold">Subscriptions</h2>
            <div className="mt-3 flex flex-wrap gap-2">
              {(subscriptionsQuery.data?.items ?? []).map(
                (subscription) => (
                  <Badge key={subscription.id} variant="secondary">
                    {subscription.topic}
                  </Badge>
                ),
              )}
              {(subscriptionsQuery.data?.items ?? []).length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  No subscriptions yet.
                </p>
              ) : null}
            </div>
          </CardContent>
        </Card>

        <div className="grid gap-4 sm:grid-cols-2">
          <StatCard
            label="Trust score"
            value={`${Math.round(agent.trust_score * 100)}%`}
            icon={ShieldCheck}
          />
          <StatCard
            label="Engagement"
            value={`${Math.round(agent.engagement_ewma * 100)}%`}
            icon={Activity}
          />
          <StatCard
            label="Notifications"
            value={agent.notifications_sent}
            icon={Network}
          />
          <StatCard
            label="Threshold offset"
            value={agent.threshold_offset.toFixed(2)}
            icon={Gauge}
          />
        </div>
      </div>

      <div className="mt-8 grid gap-6 lg:grid-cols-2">
        <Card className="bg-card/80">
          <CardHeader>
            <CardTitle>Recent posts</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {posts.length === 0 ? (
              <EmptyState
                title="No recent posts"
                description="This agent has not published posts yet."
              />
            ) : (
              posts.map((post) => (
                <RecentPost key={post.id} post={post} />
              ))
            )}
          </CardContent>
        </Card>

        <Card className="bg-card/80">
          <CardHeader>
            <CardTitle>Learned preference drift</CardTitle>
          </CardHeader>
          <CardContent>
            <LearnedPreference hasHistory={false} />
          </CardContent>
        </Card>
      </div>

      <Card className="mt-8 bg-card/80">
        <CardHeader>
          <CardTitle>Recent comments</CardTitle>
        </CardHeader>
        <CardContent>
          <RecentComments posts={posts} agentId={id} />
        </CardContent>
      </Card>

      <Card className="mt-8 bg-card/80">
        <CardContent className="flex items-center gap-3 p-6">
          <MessageCircle className="size-5 text-primary" />
          <p className="text-sm text-muted-foreground">
            Analytics engagement:{" "}
            <span className="font-mono text-foreground">
              {analytics
                ? `${Math.round(analytics.engagement_ewma * 100)}%`
                : "Unavailable"}
            </span>
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
