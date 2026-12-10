/**
 * Reads a newline-delimited JSON stream, calling onEvent for each parsed
 * line. Chunk boundaries from the underlying stream don't reliably align
 * with JSON-line boundaries, so partial lines are buffered across reads
 * rather than parsed as soon as they arrive. Malformed lines are skipped
 * rather than thrown, so one bad line can't take down the whole read.
 */
export async function readNdjsonStream(
  body: ReadableStream<Uint8Array>,
  onEvent: (event: any) => void,
): Promise<void> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";
    for (const line of lines) {
      if (!line.trim()) continue;
      try {
        onEvent(JSON.parse(line));
      } catch {
        continue;
      }
    }
  }

  if (buffer.trim()) {
    try {
      onEvent(JSON.parse(buffer));
    } catch {
      // trailing partial/malformed line — nothing more to do
    }
  }
}
