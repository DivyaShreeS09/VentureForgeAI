import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useAsync } from "../../src/hooks/useAsync";

/** Deferred promises let a test control exactly when each call resolves, so an older call can be
 * made to resolve AFTER a newer one — the exact ordering that used to let stale data win. */
function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (err: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe("useAsync", () => {
  it("does not let an older call's late resolution overwrite a newer call's result", async () => {
    const first = deferred<string>();
    const second = deferred<string>();
    let callCount = 0;
    const fn = async () => {
      callCount += 1;
      return callCount === 1 ? first.promise : second.promise;
    };

    const { result } = renderHook(() => useAsync(fn));

    // Fire the "older" call (e.g. navigating to history entry A)...
    act(() => {
      void result.current.run();
    });
    // ...then immediately fire a "newer" call before the first resolves (navigating to entry B).
    act(() => {
      void result.current.run();
    });

    // The newer call resolves first (entry B loads fast).
    await act(async () => {
      second.resolve("entry-B");
    });
    await waitFor(() => expect(result.current.data).toBe("entry-B"));

    // The older call finally resolves late — it must NOT clobber the already-applied newer result.
    await act(async () => {
      first.resolve("entry-A");
    });

    expect(result.current.data).toBe("entry-B");
    expect(result.current.loading).toBe(false);
  });

  it("does not let an older call's late failure override a newer call's success", async () => {
    const first = deferred<string>();
    const second = deferred<string>();
    let callCount = 0;
    const fn = async () => {
      callCount += 1;
      return callCount === 1 ? first.promise : second.promise;
    };

    const { result } = renderHook(() => useAsync(fn));

    act(() => {
      void result.current.run();
    });
    act(() => {
      void result.current.run();
    });

    await act(async () => {
      second.resolve("entry-B");
    });
    await waitFor(() => expect(result.current.data).toBe("entry-B"));

    await act(async () => {
      first.reject(new Error("stale network failure"));
      // Swallow the unhandled-rejection path within act — useAsync itself catches this internally.
      await first.promise.catch(() => {});
    });

    expect(result.current.data).toBe("entry-B");
    expect(result.current.error).toBeNull();
  });
});
