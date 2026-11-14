/** Read a JSON body within a byte budget, including chunked and decoded bodies. */
export async function readBoundedJson(message: Request | Response, limit: number, signal?: AbortSignal): Promise<unknown> {
  if (message.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json" ||
      !message.body || Number(message.headers.get("content-length")) > limit) {
    void message.body?.cancel().catch(() => {});
    throw new Error("Invalid JSON body");
  }
  const reader = message.body.getReader();
  const abort = () => { void reader.cancel().catch(() => {}); };
  signal?.addEventListener("abort", abort, { once: true });
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let size = 0;
  let json = "";
  try {
    signal?.throwIfAborted();
    for (;;) {
      const { done, value } = await reader.read();
      signal?.throwIfAborted();
      if (done) break;
      size += value.byteLength;
      if (size > limit) throw new Error("JSON body limit exceeded");
      json += decoder.decode(value, { stream: true });
    }
    return JSON.parse(json + decoder.decode());
  } catch (error) {
    void reader.cancel().catch(() => {});
    throw error;
  } finally {
    signal?.removeEventListener("abort", abort);
    reader.releaseLock();
  }
}
