import { useCallback, useEffect, useState } from "react";
import { apiGet, ApiRequestError, type Params } from "./client";

export interface ApiState<T> { data: T | null; loading: boolean; error: ApiRequestError | null; reload: () => void }

/** Fetch `path` with `params`; refetches when they change. `null` path = skip. */
export function useApi<T>(path: string | null, params?: Params): ApiState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(path !== null);
  const [error, setError] = useState<ApiRequestError | null>(null);
  const [tick, setTick] = useState(0);
  const key = JSON.stringify(params ?? {});

  useEffect(() => {
    if (path === null) return;
    const ctrl = new AbortController();
    setLoading(true); setError(null);
    apiGet<T>(path, JSON.parse(key) as Params, ctrl.signal)
      .then((d) => { setData(d); setLoading(false); })
      .catch((e: Error) => {
        if (e.name === "AbortError") return;
        setError(e instanceof ApiRequestError ? e : new ApiRequestError(e.message, 0, "unknown"));
        setLoading(false);
      });
    return () => ctrl.abort();
  }, [path, key, tick]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, loading, error, reload };
}
