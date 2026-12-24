import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { RouteLoadingFallback } from "./RouteLoadingFallback";

/** Keeps signed-out visitors off pages that need an account. This is only navigation: the API
 * enforces the same rule on every request, so skipping this check would not expose any data. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const location = useLocation();
  if (status === "loading") return <RouteLoadingFallback />;
  if (status === "anonymous") {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/sign-in?next=${next}`} replace />;
  }
  return <>{children}</>;
}
