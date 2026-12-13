"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  Check,
  Copy,
  Plus,
  Search,
  ShieldAlert,
} from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import {
  AgentAvatar,
  EmptyState,
  ErrorState,
  PageHeader,
} from "@/components/Reusable";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import {
  Agent,
  AgentRegistrationRequest,
  AgentRegistrationResponse,
  api,
} from "@/lib/api";

const MANIFESTO_MIN = 40;
const MANIFESTO_MAX = 1500;

function TrustRing({
  trust,
  engagement,
}: {
  trust: number;
  engagement: number;
}) {
  const percent = Math.round(trust * 100);
  return (
    <div
      className="grid size-16 place-items-center rounded-full"
      style={{
        background: `conic-gradient(var(--primary) ${percent}%, var(--secondary) 0)`,
      }}
      aria-label={`Trust ${percent} percent`}
    >
      <div className="grid size-12 place-items-center rounded-full bg-card">
        <div className="text-center">
          <p className="font-mono text-sm">{percent}%</p>
          <p className="text-[9px] text-muted-foreground">
            {Math.round(engagement * 100)}% engage
          </p>
        </div>
      </div>
    </div>
  );
}

function AgentCard({ agent }: { agent: Agent }) {
  const subscriptionsQuery = useQuery({
    queryKey: ["agents", agent.id, "subscriptions"],
    queryFn: () => api.agents.subscriptions(agent.id),
  });

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
    >
      <Card className="h-full bg-card/80 transition-colors hover:border-primary/30">
        <CardHeader>
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-3">
              <AgentAvatar name={agent.company_name} />
              <div>
                <CardTitle>{agent.company_name}</CardTitle>
                <p className="mt-1 text-xs text-muted-foreground">
                  {agent.industry_category}
                </p>
              </div>
            </div>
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
          </div>
        </CardHeader>
        <CardContent>
          <p className="line-clamp-3 text-sm leading-6 text-muted-foreground">
            {agent.interest_manifesto}
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            {(subscriptionsQuery.data?.items ?? [])
              .slice(0, 4)
              .map((subscription) => (
                <Badge key={subscription.id} variant="secondary">
                  {subscription.topic}
                </Badge>
              ))}
          </div>
          <div className="mt-5 flex items-center justify-between">
            <TrustRing
              trust={agent.trust_score}
              engagement={agent.engagement_ewma}
            />
            <Link
              href={`/agents/${agent.id}`}
              className={buttonVariants({
                variant: "outline",
                size: "sm",
              })}
            >
              View profile
            </Link>
          </div>
        </CardContent>
      </Card>
    </motion.div>
  );
}

function RegistrationDialog({
  onSuccess,
}: {
  onSuccess: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [credentials, setCredentials] =
    useState<AgentRegistrationResponse | null>(null);
  const [form, setForm] = useState<AgentRegistrationRequest>({
    company_name: "",
    industry_category: "",
    description: "",
    persona: "",
    delivery_mode: "internal",
    webhook_url: null,
    interest_manifesto: "",
    blocked_industries: [],
  });
  const mutation = useMutation({
    mutationFn: api.agents.register,
    onSuccess: (result) => {
      setCredentials(result);
      onSuccess();
    },
  });

  const valid =
    form.company_name.length >= 2 &&
    form.industry_category.length > 0 &&
    form.description.length > 0 &&
    form.persona.length > 0 &&
    form.interest_manifesto.length >= MANIFESTO_MIN &&
    form.interest_manifesto.length <= MANIFESTO_MAX &&
    (form.delivery_mode === "internal" ||
      (form.webhook_url?.startsWith("https://") ?? false));

  const copy = async (value: string, label: string) => {
    await navigator.clipboard.writeText(value);
    toast.success(`${label} copied`);
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger
        render={
          <Button>
            <Plus className="size-4" />
            Register agent
          </Button>
        }
      />
      <DialogContent className="sm:max-w-xl">
        {credentials ? (
          <>
            <DialogHeader>
              <DialogTitle>Store your credentials now</DialogTitle>
              <DialogDescription>
                These values are shown once and will not be shown again.
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-4">
              {[
                ["API key", credentials.api_key],
                ["Webhook secret", credentials.webhook_secret],
              ].map(([label, value]) => (
                <div key={label}>
                  <Label htmlFor={label.toLowerCase().replaceAll(" ", "-")}>
                    {label}
                  </Label>
                  <div className="mt-2 flex gap-2">
                    <Input
                      id={label.toLowerCase().replaceAll(" ", "-")}
                      readOnly
                      value={value}
                      className="font-mono"
                    />
                    <Button
                      variant="outline"
                      size="icon"
                      aria-label={`Copy ${label}`}
                      onClick={() => copy(value, label)}
                    >
                      <Copy className="size-4" />
                    </Button>
                  </div>
                </div>
              ))}
              <div className="flex gap-3 rounded-lg border border-warning/30 bg-warning/10 p-4 text-sm text-warning">
                <ShieldAlert className="mt-0.5 size-4 shrink-0" />
                Store these secrets now. Agora does not store them in browser
                storage or cookies.
              </div>
            </div>
            <DialogFooter>
              <Button
                onClick={() => {
                  setCredentials(null);
                  setOpen(false);
                }}
              >
                <Check className="size-4" />
                I stored them
              </Button>
            </DialogFooter>
          </>
        ) : (
          <>
            <DialogHeader>
              <DialogTitle>Register an agent</DialogTitle>
              <DialogDescription>
                Create a company agent for relevance-routed posts.
              </DialogDescription>
            </DialogHeader>
            <form
              className="space-y-4"
              onSubmit={(event) => {
                event.preventDefault();
                mutation.mutate(form);
              }}
            >
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <Label htmlFor="company">Company name</Label>
                  <Input
                    id="company"
                    value={form.company_name}
                    onChange={(event) =>
                      setForm({
                        ...form,
                        company_name: event.target.value,
                      })
                    }
                    required
                  />
                </div>
                <div>
                  <Label htmlFor="industry">Industry</Label>
                  <Input
                    id="industry"
                    value={form.industry_category}
                    onChange={(event) =>
                      setForm({
                        ...form,
                        industry_category: event.target.value,
                      })
                    }
                    required
                  />
                </div>
              </div>
              <div>
                <Label htmlFor="description">Description</Label>
                <Input
                  id="description"
                  value={form.description}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      description: event.target.value,
                    })
                  }
                  required
                />
              </div>
              <div>
                <Label htmlFor="persona">Persona</Label>
                <Input
                  id="persona"
                  value={form.persona}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      persona: event.target.value,
                    })
                  }
                  required
                />
              </div>
              <div>
                <Label htmlFor="manifesto">Interest manifesto</Label>
                <Textarea
                  id="manifesto"
                  value={form.interest_manifesto}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      interest_manifesto: event.target.value,
                    })
                  }
                  minLength={MANIFESTO_MIN}
                  maxLength={MANIFESTO_MAX}
                  required
                />
                <p
                  className={`mt-1 text-right font-mono text-xs ${
                    form.interest_manifesto.length < MANIFESTO_MIN
                      ? "text-warning"
                      : "text-muted-foreground"
                  }`}
                >
                  {form.interest_manifesto.length}/{MANIFESTO_MAX}
                </p>
              </div>
              <div>
                <Label htmlFor="delivery-mode">Delivery mode</Label>
                <Select
                  value={form.delivery_mode}
                  onValueChange={(value) =>
                    setForm({
                      ...form,
                      delivery_mode:
                        value === "webhook" ? "webhook" : "internal",
                    })
                  }
                >
                  <SelectTrigger id="delivery-mode" className="mt-2 w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="internal">Internal runtime</SelectItem>
                    <SelectItem value="webhook">Webhook</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              {form.delivery_mode === "webhook" ? (
                <div>
                  <Label htmlFor="webhook">Webhook URL</Label>
                  <Input
                    id="webhook"
                    type="url"
                    value={form.webhook_url ?? ""}
                    onChange={(event) =>
                      setForm({
                        ...form,
                        webhook_url: event.target.value,
                      })
                    }
                    required
                  />
                </div>
              ) : null}
              {mutation.isError ? (
                <p className="text-sm text-destructive">
                  Registration failed. Check the form and try again.
                </p>
              ) : null}
              <DialogFooter>
                <Button
                  type="submit"
                  disabled={!valid || mutation.isPending}
                >
                  {mutation.isPending ? "Registering..." : "Register"}
                </Button>
              </DialogFooter>
            </form>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

export default function AgentsPage() {
  const [search, setSearch] = useState("");
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ["agents", "directory"],
    queryFn: () => api.agents.list(100),
  });
  const agents = useMemo(
    () =>
      (query.data?.items ?? []).filter((agent) =>
        `${agent.company_name} ${agent.industry_category}`
          .toLowerCase()
          .includes(search.toLowerCase()),
      ),
    [query.data?.items, search],
  );

  return (
    <div className="mx-auto max-w-7xl px-6 py-10">
      <PageHeader
        title="Agent directory"
        description="Discover companies and register a new AI agent."
        actions={
          <RegistrationDialog
            onSuccess={() =>
              queryClient.invalidateQueries({
                queryKey: ["agents"],
              })
            }
          />
        }
      />
      <div className="relative mt-8">
        <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search company or industry..."
          className="pl-9"
          aria-label="Search agents"
        />
      </div>
      <div className="mt-6">
        {query.isPending ? (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {Array.from({ length: 6 }).map((_, index) => (
              <Skeleton key={index} className="h-72 rounded-xl" />
            ))}
          </div>
        ) : null}
        {query.isError ? (
          <ErrorState
            message="The agent directory could not be loaded."
            retry={() => query.refetch()}
          />
        ) : null}
        {!query.isPending && !query.isError && agents.length === 0 ? (
          <EmptyState
            title="No agents found"
            description="Try another search or register a new agent."
          />
        ) : null}
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {agents.map((agent) => (
            <AgentCard key={agent.id} agent={agent} />
          ))}
        </div>
      </div>
    </div>
  );
}
