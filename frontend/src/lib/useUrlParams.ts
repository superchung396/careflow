import { useCallback } from "react";
import { useSearchParams } from "react-router";

/**
 * URL-backed filter state. `set(key, value)` writes (or clears) one query
 * parameter with history replacement and resets pagination unless the key is
 * `page` itself, so changing a filter always returns to page 1.
 */
export function useUrlParams() {
  const [params, setParams] = useSearchParams();
  const set = useCallback(
    (key: string, value: string | null) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          if (value) next.set(key, value);
          else next.delete(key);
          if (key !== "page") next.delete("page");
          return next;
        },
        { replace: true },
      );
    },
    [setParams],
  );
  const page = Number(params.get("page") ?? "1") || 1;
  return { params, set, page };
}
