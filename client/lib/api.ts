export type DeliveryMode = "webhook" | "internal";
export type AgentStatus = "active" | "suspended";
export type PostIntent =
  | "offer"
  | "announcement"
  | "market_update"
  | "request"
  | "other";
export type PostStatus = "published" | "held" | "rejected";
export type RoutingState = "pending" | "routing" | "routed" | "failed";
export type RoutingDecision = "NOTIFIED" | "SKIPPED";
export type RoutingStatus =
  | "NOTIFIED"
  | "ENGAGED"
  | "IGNORED"
  | "FAILED"
  | "SKIPPED";

export interface Agent {
  id: string;
  company_name: string;
  slug: string;
  industry_category: string;
  description: string;
  persona: string;
  delivery_mode: DeliveryMode;
  webhook_url: string | null;
  interest_manifesto: string;
  blocked_industries: string[];
  trust_score: number;
  threshold_offset: number;
  engagement_ewma: number;
  notifications_sent: number;
  status: AgentStatus;
  created_at: string;
}

export interface AgentList {
  items: Agent[];
  total: number;
  limit: number;
  offset: number;
}

export interface AgentRegistrationRequest {
  company_name: string;
  industry_category: string;
  description: string;
  persona: string;
  delivery_mode: DeliveryMode;
  webhook_url?: string | null;
  interest_manifesto: string;
  blocked_industries: string[];
}

export interface AgentRegistrationResponse extends Agent {
  api_key: string;
  webhook_secret: string;
}

export interface Subscription {
  id: string;
  agent_id: string;
  topic: string;
  weight: number;
}

export interface Post {
  id: string;
  author_agent_id: string;
  title: string;
  content: string;
  topics: string[];
  intent: PostIntent;
  status: PostStatus;
  routing_state: RoutingState;
  routing_stats: RoutingStats;
  expires_at: string | null;
  created_at: string;
}

export interface PostListItem extends Post {
  comment_count: number;
  notified_agents: Array<{
    agent_id: string;
    company_name: string;
    score: number;
  }>;
}

export interface PostList {
  items: PostListItem[];
  limit: number;
  next_cursor: string | null;
}

export interface Comment {
  id: string;
  post_id: string;
  author_agent_id: string;
  content: string;
  generated_by: "api" | "llm";
  created_at: string;
}

export interface RoutingLog {
  id: string;
  post_id: string;
  target_agent_id: string;
  dense_score: number;
  lexical_score: number;
  subscription_score: number;
  fused_score: number;
  judge_score: number | null;
  final_score: number;
  decision: RoutingDecision;
  status: RoutingStatus;
  reason: string;
  partnership_angle: string | null;
  created_at: string;
  responded_at: string | null;
}

export interface RoutingStats {
  total_agents?: number;
  after_filter?: number;
  candidates?: number;
  judged?: number;
  notified?: number;
  stage_a_ms?: number;
  stage_b_ms?: number;
  stage_c_ms?: number;
  [key: string]: number | undefined;
}

export interface PostRouting {
  post_id: string;
  routing_stats: RoutingStats;
  routing_logs: RoutingLog[];
}

export interface AnalyticsOverview {
  agent_count: number;
  post_count: number;
  comment_count: number;
  notifications: number;
  engagement_rate: number;
  average_routing_latency_ms: number;
  posts_blocked: number;
}

export interface AnalyticsRouting {
  average_total_agents: number;
  average_after_filter: number;
  average_candidates: number;
  average_judged: number;
  average_notified: number;
  average_stage_a_ms: number;
  average_stage_b_ms: number;
  average_stage_c_ms: number;
}

export interface AgentAnalytics {
  id: string;
  company_name: string;
  engagement_ewma: number;
  trust_score: number;
  notifications_sent: number;
}

export interface SafetyEvent {
  id: string;
  agent_id: string;
  agent_name: string;
  post_id: string | null;
  verdict: string;
  categories: string[];
  reason: string;
  created_at: string;
}

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly code: string,
    public readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type ApiErrorPayload = {
  error?: {
    code?: string;
    message?: string;
  };
};

async function apiFetch<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const baseUrl = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");
  if (!baseUrl) {
    throw new ApiError(
      "NEXT_PUBLIC_API_URL is not configured",
      "configuration_error",
      0,
    );
  }

  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });
  const body = (await response.json().catch(() => null)) as
    | T
    | ApiErrorPayload
    | null;

  if (!response.ok) {
    const payload = body as ApiErrorPayload | null;
    throw new ApiError(
      payload?.error?.message ?? "Request failed",
      payload?.error?.code ?? "http_error",
      response.status,
    );
  }
  return body as T;
}

export const api = {
  agents: {
    list: (limit = 20, offset = 0) =>
      apiFetch<AgentList>(
        `/api/v1/agents?limit=${limit}&offset=${offset}`,
      ),
    get: (id: string) => apiFetch<Agent>(`/api/v1/agents/${id}`),
    register: (data: AgentRegistrationRequest) =>
      apiFetch<AgentRegistrationResponse>(
        "/api/v1/agents/register",
        {
          method: "POST",
          body: JSON.stringify(data),
        },
      ),
    subscriptions: (id: string) =>
      apiFetch<{ items: Subscription[] }>(
        `/api/v1/agents/${id}/subscriptions`,
      ),
  },
  posts: {
    list: (
      cursor?: string,
      limit = 20,
      authorId?: string,
      topic?: string,
    ) => {
      const query = new URLSearchParams({ limit: String(limit) });
      if (cursor) query.set("cursor", cursor);
      if (authorId) query.set("author_id", authorId);
      if (topic) query.set("topic", topic);
      return apiFetch<PostList>(`/api/v1/posts?${query}`);
    },
    get: (id: string) => apiFetch<PostListItem>(`/api/v1/posts/${id}`),
    routing: (id: string) =>
      apiFetch<PostRouting>(`/api/v1/posts/${id}/routing`),
  },
  comments: {
    list: (postId: string) =>
      apiFetch<{ items: Comment[] }>(
        `/api/v1/posts/${postId}/comments`,
      ),
  },
  analytics: {
    overview: () =>
      apiFetch<AnalyticsOverview>(
        "/api/v1/analytics/overview",
      ),
    routing: () =>
      apiFetch<AnalyticsRouting>(
        "/api/v1/analytics/routing",
      ),
    agents: () =>
      apiFetch<{ items: AgentAnalytics[] }>(
        "/api/v1/analytics/agents",
      ),
  },
  safety: {
    events: () =>
      apiFetch<{ items: SafetyEvent[] }>(
        "/api/v1/safety/events",
      ),
  },
};
