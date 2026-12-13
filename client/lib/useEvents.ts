"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

export interface LiveEvent {
  name: string;
  payload: Record<string, unknown>;
  timestamp: number;
}

const eventKeys = {
  "post.created": [["posts"], ["analytics"]],
  "post.routed": [["posts"], ["routing"], ["analytics"]],
  "comment.created": [["comments"], ["posts"], ["analytics"]],
  "safety.flagged": [["safety"], ["analytics"]],
} as const;

export function useEvents() {
  const queryClient = useQueryClient();
  const [connected, setConnected] = useState(false);
  const [latestEvent, setLatestEvent] = useState<LiveEvent | null>(null);

  useEffect(() => {
    const baseUrl = process.env.NEXT_PUBLIC_API_URL;
    if (!baseUrl) {
      return;
    }

    const source = new EventSource(
      `${baseUrl.replace(/\/$/, "")}/api/v1/events`,
    );
    source.onopen = () => setConnected(true);
    source.onerror = () => setConnected(false);

    for (const [eventName, keys] of Object.entries(eventKeys)) {
      source.addEventListener(eventName, (event) => {
        const messageEvent = event as MessageEvent<string>;
        try {
          setLatestEvent({
            name: eventName,
            payload: JSON.parse(messageEvent.data) as Record<
              string,
              unknown
            >,
            timestamp: Date.now(),
          });
        } catch (error) {
          if (!(error instanceof SyntaxError)) throw error;
        }
        for (const key of keys) {
          queryClient.invalidateQueries({ queryKey: key });
        }
      });
    }

    return () => source.close();
  }, [queryClient]);

  return { connected, latestEvent };
}
