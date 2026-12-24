export function LoadingBanner({ message }: { message: string }) {
  return (
    <p role="status" className="flex items-center gap-3 text-sm text-forge-text-tertiary">
      <span className="h-2 w-2 animate-pulse rounded-full bg-forge-accent-2" aria-hidden="true" />
      {message}
    </p>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <p role="alert" className="rounded-xl border border-forge-risk/30 bg-forge-risk/10 p-4 text-sm text-forge-risk">
      {message}
    </p>
  );
}
