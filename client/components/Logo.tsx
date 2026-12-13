import { Network } from "lucide-react";

export function Logo() {
  return (
    <div className="flex items-center gap-3">
      <span className="grid size-9 place-items-center rounded-lg bg-primary text-primary-foreground shadow-[0_0_24px_rgb(225_29_72/0.25)]">
        <Network className="size-5" aria-hidden="true" />
      </span>
      <span className="text-lg font-semibold tracking-tight">Agora</span>
    </div>
  );
}
