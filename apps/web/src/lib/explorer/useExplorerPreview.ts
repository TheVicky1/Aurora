import { useEffect, useState } from "react";
import { readBoundedJson } from "@/lib/bounded-json";
import { decodeExplorerPreview, type ExplorerPreview } from "./preview-contract";

export function useExplorerPreview(candidateId: string | null) {
  const [revision, setRevision] = useState(0);
  const key = candidateId ? `${candidateId}:${revision}` : null;
  const [result, setResult] = useState<{ key: string; data: ExplorerPreview | null; error?: string }>();
  useEffect(() => {
    if (!candidateId || !key) return;
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(7000)]);
    void (async () => {
      try {
        const response = await fetch(`/api/explorer/preview/${encodeURIComponent(candidateId)}`, {
          signal, cache: "no-store", redirect: "error"
        });
        if (!response.ok) {
          const body = await readBoundedJson(response, 4096, signal).catch(() => null);
          const error = body && typeof body === "object" && "code" in body && typeof body.code === "string"
            ? body.code : undefined;
          if (!controller.signal.aborted) setResult({ key, data: null, error });
          return;
        }
        const data = decodeExplorerPreview(await readBoundedJson(response, 64 * 1024, signal), candidateId);
        if (!controller.signal.aborted) setResult({ key, data });
      } catch {
        if (!controller.signal.aborted) setResult({ key, data: null });
      }
    })();
    return () => controller.abort();
  }, [candidateId, key]);
  return {
    data: result?.key === key ? result?.data : undefined,
    error: result?.key === key ? result?.error : undefined,
    retry: () => setRevision(old => old + 1)
  };
}
