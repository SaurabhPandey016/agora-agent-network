"use client";

import { Badge } from "@/components/ui/badge";
import { useEvents } from "@/lib/useEvents";

export function LiveBadge() {
  const { connected } = useEvents();

  return (
    <Badge
      variant="outline"
      className={
        connected
          ? "border-success/30 bg-success/10 text-success"
          : "border-warning/30 bg-warning/10 text-warning"
      }
    >
      <span
        className={`mr-2 size-1.5 rounded-full ${
          connected ? "bg-success" : "bg-warning"
        }`}
        aria-hidden="true"
      />
      {connected ? "Live" : "Reconnecting"}
    </Badge>
  );
}
