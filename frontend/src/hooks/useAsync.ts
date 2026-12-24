import { useCallback, useRef, useState } from "react";
import { ApiError } from "../services/api";

type AsyncState<T> = {
  data: T | null;
  loading: boolean;
  error: string | null;
  /** The real HTTP status of a failed request, when it was an `ApiError` — lets a caller tell a
   * genuine "this ID no longer exists" (404) apart from a transient network/server failure,
   * without a second duplicate fetch just to inspect the status code. `null` otherwise. */
  errorStatus: number | null;
};

/** Wraps an async call with loading/error/data state so pages don't repeat this boilerplate. */
export function useAsync<T, Args extends unknown[]>(fn: (...args: Args) => Promise<T>) {
  const [state, setState] = useState<AsyncState<T>>({ data: null, loading: false, error: null, errorStatus: null });
  // Race-condition guard (Stale Result Prevention): two `run()` calls in flight at once — e.g. a
  // founder navigating from history entry A to entry B before A's request has resolved — must
  // never let the OLDER call's resolution clobber state a NEWER call already applied. Each call
  // stamps and later checks this monotonic counter; a call whose stamp no longer matches the
  // latest one by the time it resolves silently drops its own state update (the newer call either
  // already succeeded or is still in flight and will report for itself).
  const latestCallId = useRef(0);

  const run = useCallback(
    async (...args: Args) => {
      const callId = ++latestCallId.current;
      setState({ data: null, loading: true, error: null, errorStatus: null });
      try {
        const data = await fn(...args);
        if (callId === latestCallId.current) setState({ data, loading: false, error: null, errorStatus: null });
        return data;
      } catch (err) {
        // err.detail is `unknown` — FastAPI's automatic 422 validation responses send it as an
        // array of Pydantic error objects, not a string, which `String(...)` would otherwise
        // stringify to the literal text "[object Object]". Only trust `detail` when it's really
        // a string; ApiError's own constructor already computed a safe message otherwise.
        const message =
          err instanceof ApiError ? (typeof err.detail === "string" ? err.detail : err.message) : "Unexpected error";
        const errorStatus = err instanceof ApiError ? err.status : null;
        if (callId === latestCallId.current) setState({ data: null, loading: false, error: message, errorStatus });
        return null;
      }
    },
    [fn],
  );

  return { ...state, run };
}
