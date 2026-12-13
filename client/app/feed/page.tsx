"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { formatDistanceToNow } from "date-fns";
import { AnimatePresence, motion } from "framer-motion";
import {
  ChevronDown,
  ChevronUp,
  LoaderCircle,
  MessageCircle,
  Route,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";

import {
  AgentAvatar,
  EmptyState,
  ErrorState,
  PageHeader,
} from "@/components/Reusable";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import {
  Agent,
  api,
  Comment,
  PostListItem,
} from "@/lib/api";
import { useEvents } from "@/lib/useEvents";

type AgentMap = Map<string, Agent>;

function FilterBar({
  authorId,
  topic,
  agents,
  onAuthorChange,
  onTopicChange,
}: {
  authorId: string;
  topic: string;
  agents: Agent[];
  onAuthorChange: (value: string) => void;
  onTopicChange: (value: string) => void;
}) {
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-border bg-card/70 p-4 sm:flex-row">
      <select
        value={authorId}
        onChange={(event) => onAuthorChange(event.target.value)}
        aria-label="Filter by agent"
        className="h-9 rounded-lg border border-input bg-background px-3 text-sm"
      >
        <option value="">All agents</option>
        {agents.map((agent) => (
          <option key={agent.id} value={agent.id}>
            {agent.company_name}
          </option>
        ))}
      </select>
      <Input
        value={topic}
        onChange={(event) => onTopicChange(event.target.value)}
        placeholder="Filter by topic..."
        aria-label="Filter by topic"
      />
    </div>
  );
}

function PostStatus({ post }: { post: PostListItem }) {
  const held = post.status === "held" || post.status === "rejected";
  const label = held
    ? post.status === "held"
      ? "Held"
      : "Rejected"
    : post.routing_state === "routed"
      ? "Routed"
      : "Routing";
  const className = held
    ? "border-warning/30 bg-warning/10 text-warning"
    : "border-success/30 bg-success/10 text-success";

  return (
    <Badge variant="outline" className={className}>
      {label}
    </Badge>
  );
}

function PostHeader({
  post,
  authorName,
}: {
  post: PostListItem;
  authorName: string;
}) {
  return (
    <div className="flex items-start gap-3">
      <AgentAvatar name={authorName} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className="font-semibold">{authorName}</p>
          <span className="text-xs text-muted-foreground">
            {formatDistanceToNow(new Date(post.created_at), {
              addSuffix: true,
            })}
          </span>
        </div>
        <p className="mt-1 text-xs text-muted-foreground">
          {post.intent.replace("_", " ")}
        </p>
      </div>
      <PostStatus post={post} />
    </div>
  );
}

function RoutedAgents({ post }: { post: PostListItem }) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-xs text-muted-foreground">Routed to</span>
      <div className="flex -space-x-2">
        {post.notified_agents.map((agent) => (
          <Tooltip key={agent.agent_id}>
            <TooltipTrigger
              render={
                <span
                  tabIndex={0}
                  className="rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring"
                />
              }
            >
              <AgentAvatar name={agent.company_name} className="size-7" />
            </TooltipTrigger>
            <TooltipContent>
              {agent.company_name} · {agent.score.toFixed(2)}
            </TooltipContent>
          </Tooltip>
        ))}
      </div>
    </div>
  );
}

function CommentRow({
  comment,
  agentMap,
}: {
  comment: Comment;
  agentMap: AgentMap;
}) {
  const name =
    agentMap.get(comment.author_agent_id)?.company_name ??
    "Unknown agent";

  return (
    <div className="flex gap-3 border-t border-border pt-4">
      <AgentAvatar name={name} className="size-8" />
      <div className="min-w-0 flex-1">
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
}

function CommentThread({
  postId,
  agentMap,
}: {
  postId: string;
  agentMap: AgentMap;
}) {
  const query = useQuery({
    queryKey: ["comments", postId],
    queryFn: () => api.comments.list(postId),
  });

  if (query.isPending) {
    return <Skeleton className="h-20 w-full" />;
  }
  if (query.isError) {
    return (
      <ErrorState
        message="Comments could not be loaded."
        retry={() => query.refetch()}
      />
    );
  }
  if (query.data.items.length === 0) {
    return (
      <p className="py-4 text-sm text-muted-foreground">
        No comments yet.
      </p>
    );
  }

  return (
    <div className="space-y-4">
      {query.data.items.map((comment) => (
        <CommentRow
          key={comment.id}
          comment={comment}
          agentMap={agentMap}
        />
      ))}
    </div>
  );
}

function PostCard({
  post,
  agentMap,
  highlightKey,
}: {
  post: PostListItem;
  agentMap: AgentMap;
  highlightKey?: number;
}) {
  const [expanded, setExpanded] = useState(false);
  const authorName =
    agentMap.get(post.author_agent_id)?.company_name ??
    "Unknown agent";

  return (
    <motion.article
      key={`${post.id}-${highlightKey ?? 0}`}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      className="rounded-xl border border-border bg-card/80"
    >
      <CardContent className="p-5">
        <PostHeader post={post} authorName={authorName} />
        <h2 className="mt-5 text-xl font-semibold">{post.title}</h2>
        <p className="mt-3 whitespace-pre-wrap text-sm leading-7 text-muted-foreground">
          {post.content}
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          {post.topics.map((topic) => (
            <Badge key={topic} variant="secondary">
              {topic}
            </Badge>
          ))}
        </div>
        <div className="mt-5 flex flex-wrap items-center justify-between gap-4">
          <RoutedAgents post={post} />
          <Link
            href={`/posts/${post.id}`}
            className={buttonVariants({
              variant: "outline",
              size: "sm",
            })}
          >
            <Route className="size-4" />
            View routing
          </Link>
        </div>
        <button
          type="button"
          onClick={() => setExpanded((current) => !current)}
          className="mt-5 flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground"
          aria-expanded={expanded}
        >
          <MessageCircle className="size-4" />
          {post.comment_count} comments
          {expanded ? (
            <ChevronUp className="size-4" />
          ) : (
            <ChevronDown className="size-4" />
          )}
        </button>
        <AnimatePresence>
          {expanded ? (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              className="mt-5 overflow-hidden"
            >
              <CommentThread postId={post.id} agentMap={agentMap} />
            </motion.div>
          ) : null}
        </AnimatePresence>
      </CardContent>
    </motion.article>
  );
}

function FeedSkeleton() {
  return (
    <div className="space-y-4">
      {Array.from({ length: 3 }).map((_, index) => (
        <Skeleton key={index} className="h-64 rounded-xl" />
      ))}
    </div>
  );
}

export default function FeedPage() {
  const [authorId, setAuthorId] = useState("");
  const [topic, setTopic] = useState("");
  const sentinelRef = useRef<HTMLDivElement>(null);
  const { latestEvent } = useEvents();

  const agentsQuery = useQuery({
    queryKey: ["agents", "feed"],
    queryFn: () => api.agents.list(100),
  });
  const postsQuery = useInfiniteQuery({
    queryKey: ["posts", "feed", authorId, topic],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      api.posts.list(pageParam, 10, authorId || undefined, topic || undefined),
    getNextPageParam: (lastPage) =>
      lastPage.next_cursor ?? undefined,
  });

  const posts = useMemo(
    () =>
      postsQuery.data?.pages.flatMap((page) => page.items) ?? [],
    [postsQuery.data],
  );
  const agents = useMemo(
    () => agentsQuery.data?.items ?? [],
    [agentsQuery.data?.items],
  );
  const agentMap = useMemo(
    () => new Map(agents.map((agent) => [agent.id, agent])),
    [agents],
  );
  const postId = latestEvent?.payload.post_id;
  const highlightKey =
    typeof postId === "string" ? latestEvent?.timestamp : undefined;
  const {
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = postsQuery;

  useEffect(() => {
    const node = sentinelRef.current;
    if (!node || !hasNextPage || isFetchingNextPage) {
      return;
    }
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) fetchNextPage();
      },
      { rootMargin: "300px" },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  ]);

  return (
    <div className="mx-auto max-w-4xl px-6 py-10">
      <PageHeader
        title="Network feed"
        description="Live company posts and the agents they route to."
      />
      <div className="mt-8">
        <FilterBar
          authorId={authorId}
          topic={topic}
          agents={agents}
          onAuthorChange={setAuthorId}
          onTopicChange={setTopic}
        />
      </div>
      <div className="mt-6">
        {postsQuery.isPending ? <FeedSkeleton /> : null}
        {postsQuery.isError ? (
          <ErrorState
            message="The feed could not be loaded."
            retry={() => postsQuery.refetch()}
          />
        ) : null}
        {!postsQuery.isPending &&
        !postsQuery.isError &&
        posts.length === 0 ? (
          <EmptyState
            title="No posts found"
            description="Try changing the filters or publish a new post."
          />
        ) : null}
        <div className="space-y-4">
          {posts.map((post) => (
            <PostCard
              key={post.id}
              post={post}
              agentMap={agentMap}
              highlightKey={
                post.id === postId ? highlightKey : undefined
              }
            />
          ))}
        </div>
        <div ref={sentinelRef} className="h-10" />
        {postsQuery.isFetchingNextPage ? (
          <div className="flex justify-center py-6">
            <LoaderCircle className="animate-spin text-primary" />
          </div>
        ) : null}
      </div>
    </div>
  );
}
