import { Component, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  error: Error | null;
}

/** Shows a message and a way forward when rendering fails, instead of the blank page React
 * leaves. */
export class RootErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: { componentStack: string }) {

    console.error("VentureForgeAI crashed while rendering:", error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      return (
        <main className="flex min-h-[100dvh] w-full flex-col items-center justify-center gap-4 bg-forge-canvas px-6 text-center font-forge-sans">
          <p className="font-forge-sans text-forge-5 font-medium text-forge-text">Something went wrong on this screen.</p>
          <p className="max-w-md text-forge-2 text-forge-text-secondary">
            Your analysis itself is safe — this is just a display error. Reloading the page will get you back to it.
          </p>
          <button
            onClick={() => window.location.reload()}
            className="mt-2 rounded-forge-md border border-forge-text/[.16] px-4 py-2 text-forge-2 font-medium text-forge-text transition-colors hover:border-forge-accent/50"
          >
            Reload
          </button>
        </main>
      );
    }
    return this.props.children;
  }
}
