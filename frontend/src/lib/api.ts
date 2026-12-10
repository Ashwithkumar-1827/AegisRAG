import type {
  ErrorEvent,
  ExecutionTrace,
  HealthResponse,
  IngestResponse,
  JobStatusResponse,
  StepEvent,
  TokenEvent,
} from "./types";

export interface StreamCallbacks {
  onStep: (step: StepEvent) => void;
  onTrace: (trace: ExecutionTrace) => void;
  onToken: (token: TokenEvent) => void;
  onError: (err: ErrorEvent) => void;
  onDone?: () => void;
}

function parseSseBlock(block: string, callbacks: StreamCallbacks): void {
  const lines = block.split(/\r?\n/);
  let eventName = "message";
  const dataLines: string[] = [];

  for (const line of lines) {
    if (line.startsWith("event:")) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trim());
    }
  }

  if (dataLines.length === 0) return;
  const rawJson = dataLines.join("\n");

  try {
    const parsed = JSON.parse(rawJson);
    switch (eventName) {
      case "step":
        callbacks.onStep(parsed as StepEvent);
        break;
      case "trace":
        callbacks.onTrace(parsed as ExecutionTrace);
        break;
      case "token":
        callbacks.onToken(parsed as TokenEvent);
        break;
      case "error":
        callbacks.onError(parsed as ErrorEvent);
        break;
      case "done":
        callbacks.onDone?.();
        break;
      default:
        break;
    }
  } catch {
    // Ignore malformed partial frames
  }
}

export async function streamQuery(
  query: string,
  callbacks: StreamCallbacks,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch("/api/v1/query", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, stream: true }),
    signal,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) message = String(errBody.detail);
    } catch {
      // Keep default status message
    }
    callbacks.onError({ code: `HTTP_${res.status}`, message });
    return;
  }

  if (!res.body) {
    callbacks.onError({
      code: "NO_STREAM",
      message: "ReadableStream not available in browser response.",
    });
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split(/\r?\n\r?\n/);
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      if (frame.trim()) {
        parseSseBlock(frame, callbacks);
      }
    }
  }

  if (buffer.trim()) {
    parseSseBlock(buffer, callbacks);
  }
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch("/health", { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Health check failed: ${res.status}`);
  }
  return (await res.json()) as HealthResponse;
}

export async function uploadKnowledgeFile(file: File): Promise<IngestResponse> {
  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch("/api/v1/ingest", {
    method: "POST",
    body: formData,
  });

  if (!res.ok) {
    let message = `Upload failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) message = String(errBody.detail);
    } catch {
      // ignore
    }
    throw new Error(message);
  }

  return (await res.json()) as IngestResponse;
}

export async function pollIngestJob(jobId: string): Promise<JobStatusResponse> {
  const res = await fetch(`/api/v1/ingest/${encodeURIComponent(jobId)}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch job status (${res.status})`);
  }
  return (await res.json()) as JobStatusResponse;
}
