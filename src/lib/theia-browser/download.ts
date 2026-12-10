/**
 * Downloads a model file with progress, keeping it in the browser's Cache
 * Storage so the next visit starts without downloading it again.
 */

const CACHE = "theia-models-v1";

export async function download(
  url: string,
  onProgress: (loaded: number, total: number) => void,
): Promise<ArrayBuffer> {
  const cache = typeof caches !== "undefined" ? await caches.open(CACHE).catch(() => null) : null;
  const cached = await cache?.match(url);
  if (cached) {
    const buffer = await cached.arrayBuffer();
    onProgress(buffer.byteLength, buffer.byteLength);
    return buffer;
  }
  const response = await fetch(url);
  if (!response.ok || !response.body)
    throw new Error(`Couldn't download ${url} (${response.status})`);
  const total = Number(response.headers.get("content-length")) || 0;
  const reader = response.body.getReader();
  const chunks: Uint8Array[] = [];
  let loaded = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    loaded += value.byteLength;
    onProgress(loaded, Math.max(total, loaded));
  }
  const bytes = new Uint8Array(loaded);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  // Keeping a copy is a bonus: a full or blocked cache must not stop Theia.
  await cache?.put(url, new Response(bytes.slice(0))).catch(() => undefined);
  return bytes.buffer;
}
