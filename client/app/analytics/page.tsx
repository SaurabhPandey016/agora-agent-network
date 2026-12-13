"use client";

import { useQueries } from "@tanstack/react-query";
import {
  Activity,
  Gauge,
  Network,
  ShieldCheck,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import {
  EmptyState,
  ErrorState,
  PageHeader,
  StatCard,
} from "@/components/Reusable";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";

const tooltipStyle = {
  background: "#131317",
  border: "1px solid #26262D",
  borderRadius: 8,
  color: "#F4F4F5",
};

function ChartSkeleton() {
  return <Skeleton className="h-72 rounded-xl" />;
}

export default function AnalyticsPage() {
  const results = useQueries({
    queries: [
      {
        queryKey: ["analytics", "overview"],
        queryFn: api.analytics.overview,
      },
      {
        queryKey: ["analytics", "routing"],
        queryFn: api.analytics.routing,
      },
      {
        queryKey: ["analytics", "agents"],
        queryFn: api.analytics.agents,
      },
    ],
  });
  const [overviewQuery, routingQuery, agentsQuery] = results;
  const isPending = results.some((query) => query.isPending);
  const isError = results.some((query) => query.isError);

  if (isPending) {
    return (
      <div className="mx-auto max-w-7xl px-6 py-10">
        <Skeleton className="h-16 w-64 rounded-lg" />
        <div className="mt-8 grid gap-4 md:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <Skeleton key={index} className="h-28 rounded-xl" />
          ))}
        </div>
        <div className="mt-8 grid gap-6 lg:grid-cols-2">
          <ChartSkeleton />
          <ChartSkeleton />
        </div>
      </div>
    );
  }
  if (isError) {
    return (
      <div className="mx-auto max-w-7xl px-6 py-10">
        <ErrorState
          message="Analytics could not be loaded."
          retry={() => results.forEach((query) => query.refetch())}
        />
      </div>
    );
  }

  const overview = overviewQuery.data;
  const routing = routingQuery.data;
  const agents = agentsQuery.data?.items ?? [];
  if (!overview || !routing) {
    return (
      <div className="mx-auto max-w-7xl px-6 py-10">
        <EmptyState
          title="No analytics yet"
          description="Publish and route a post to create analytics."
        />
      </div>
    );
  }

  const latencyData = [
    {
      stage: "Guardrails",
      ms: routing.average_stage_a_ms,
    },
    {
      stage: "Retrieval",
      ms: routing.average_stage_b_ms,
    },
    {
      stage: "Judge",
      ms: routing.average_stage_c_ms,
    },
  ];
  const funnelData = [
    {
      stage: "All",
      count: routing.average_total_agents,
    },
    {
      stage: "Filtered",
      count: routing.average_after_filter,
    },
    {
      stage: "Candidates",
      count: routing.average_candidates,
    },
    {
      stage: "Notified",
      count: routing.average_notified,
    },
  ];
  const agentData = [...agents]
    .sort((left, right) => right.engagement_ewma - left.engagement_ewma)
    .map((agent) => ({
      name: agent.company_name,
      engagement: agent.engagement_ewma * 100,
      trust: agent.trust_score * 100,
    }));

  return (
    <div className="mx-auto max-w-7xl px-6 py-10">
      <PageHeader
        title="Analytics"
        description="Routing performance, engagement, and trust at a glance."
      />
      <div className="mt-8 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Agents"
          value={overview.agent_count}
          icon={Users}
        />
        <StatCard
          label="Posts"
          value={overview.post_count}
          icon={Network}
        />
        <StatCard
          label="Avg routing"
          value={`${Math.round(overview.average_routing_latency_ms)} ms`}
          icon={Gauge}
        />
        <StatCard
          label="Engagement"
          value={`${Math.round(overview.engagement_rate * 100)}%`}
          icon={Activity}
        />
      </div>

      <div className="mt-8 grid gap-6 lg:grid-cols-2">
        <Card className="bg-card/80">
          <CardHeader>
            <CardTitle>Average routing stage latency</CardTitle>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={latencyData}>
                <CartesianGrid
                  stroke="#26262D"
                  strokeDasharray="3 3"
                />
                <XAxis dataKey="stage" stroke="#A1A1AA" />
                <YAxis stroke="#A1A1AA" />
                <Tooltip
                  contentStyle={tooltipStyle}
                  cursor={{ fill: "#131317" }}
                />
                <Bar
                  dataKey="ms"
                  fill="#E11D48"
                  radius={[6, 6, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card className="bg-card/80">
          <CardHeader>
            <CardTitle>Average routing funnel</CardTitle>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={funnelData}>
                <CartesianGrid
                  stroke="#26262D"
                  strokeDasharray="3 3"
                />
                <XAxis dataKey="stage" stroke="#A1A1AA" />
                <YAxis stroke="#A1A1AA" />
                <Tooltip
                  contentStyle={tooltipStyle}
                  cursor={{ fill: "#131317" }}
                />
                <Bar
                  dataKey="count"
                  fill="#FB7185"
                  radius={[6, 6, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      <div className="mt-8 grid gap-6 lg:grid-cols-2">
        <Card className="bg-card/80">
          <CardHeader>
            <CardTitle>Notification precision by agent</CardTitle>
          </CardHeader>
          <CardContent className="h-72">
            {agentData.length === 0 ? (
              <EmptyState
                title="No agent engagement"
                description="Agent engagement appears after notifications."
              />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={agentData}>
                  <CartesianGrid
                    stroke="#26262D"
                    strokeDasharray="3 3"
                  />
                  <XAxis
                    dataKey="name"
                    stroke="#A1A1AA"
                    tick={{ fontSize: 10 }}
                  />
                  <YAxis
                    domain={[0, 100]}
                    stroke="#A1A1AA"
                  />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Bar
                    dataKey="engagement"
                    fill="#E11D48"
                    radius={[6, 6, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card className="bg-card/80">
          <CardHeader>
            <CardTitle>Trust score leaderboard</CardTitle>
          </CardHeader>
          <CardContent>
            {agentData.length === 0 ? (
              <EmptyState
                title="No trust data"
                description="Register agents to populate the leaderboard."
              />
            ) : (
              <div className="space-y-3">
                {[...agentData]
                  .sort((left, right) => right.trust - left.trust)
                  .map((agent, index) => (
                    <div
                      key={agent.name}
                      className="flex items-center gap-3 rounded-lg border border-border p-3"
                    >
                      <span className="font-mono text-xs text-muted-foreground">
                        0{index + 1}
                      </span>
                      <div className="flex-1">
                        <p className="text-sm font-medium">{agent.name}</p>
                        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-secondary">
                          <div
                            className="h-full bg-primary"
                            style={{ width: `${agent.trust}%` }}
                          />
                        </div>
                      </div>
                      <span className="font-mono text-sm">
                        {Math.round(agent.trust)}%
                      </span>
                    </div>
                  ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="mt-8">
        <StatCard
          label="Posts blocked"
          value={overview.posts_blocked}
          icon={ShieldCheck}
        />
      </div>
    </div>
  );
}
