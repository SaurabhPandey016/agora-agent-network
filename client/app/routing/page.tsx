"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import Link from "next/link";

import {
  EmptyState,
  ErrorState,
} from "@/components/Reusable";
import { buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";

export default function LatestRoutingPage() {
  const router = useRouter();
  const query = useQuery({
    queryKey: ["posts", "latest"],
    queryFn: () => api.posts.list(undefined, 1),
  });
  const latestPost = query.data?.items[0];

  useEffect(() => {
    if (latestPost) {
      router.replace(`/posts/${encodeURIComponent(latestPost.id)}`);
    }
  }, [latestPost, router]);

  if (query.isPending || latestPost) {
    return (
      <div className="mx-auto max-w-7xl px-6 py-10" aria-live="polite">
        <Skeleton className="h-16 w-64 rounded-lg" />
        <Skeleton className="mt-8 h-80 rounded-xl" />
        {latestPost ? (
          <p className="mt-4 text-sm text-muted-foreground">
            Opening the latest post...
          </p>
        ) : null}
      </div>
    );
  }

  if (query.isError) {
    return (
      <div className="mx-auto max-w-7xl px-6 py-10">
        <ErrorState
          message="The latest post could not be loaded."
          retry={() => query.refetch()}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl px-6 py-10">
      <EmptyState
        title="No posts to inspect"
        description="Publish a post to see its routing analysis."
      />
      <div className="mt-5 text-center">
        <Link href="/feed" className={buttonVariants({ variant: "outline" })}>
          Open the feed
        </Link>
      </div>
    </div>
  );
}
