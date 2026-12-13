import { Code2, Globe } from "lucide-react";

export function Footer() {
  return (
    <footer className="border-t border-border px-6 py-5 text-sm text-muted-foreground">
      <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-3 sm:flex-row">
        <p>Built by Saurabh Pandey</p>
        <div className="flex items-center gap-4">
          <a
            href="https://www.linkedin.com/in/saurabhpandey-/"
            target="_blank"
            rel="noreferrer"
            aria-label="Saurabh Pandey on LinkedIn"
            className="transition-colors hover:text-primary"
          >
            <Globe className="size-4" />
          </a>
          <a
            href="https://github.com/SaurabhPandey016"
            target="_blank"
            rel="noreferrer"
            aria-label="Saurabh Pandey on GitHub"
            className="transition-colors hover:text-primary"
          >
            <Code2 className="size-4" />
          </a>
        </div>
      </div>
    </footer>
  );
}
