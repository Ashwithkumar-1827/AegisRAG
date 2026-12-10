"use client";

import { create } from "zustand";
import { fetchHealth, streamQuery } from "@/lib/api";
import type {
  ChatMessage,
  ExecutionTrace,
  HealthResponse,
  InspectorTab,
  StepEvent,
} from "@/lib/types";

interface AgentStore {
  messages: ChatMessage[];
  selectedMessageId: string | null;
  activeTab: InspectorTab;
  isStreaming: boolean;
  liveSteps: StepEvent[];
  health: HealthResponse | null;
  isIngestModalOpen: boolean;

  sendQuery: (query: string) => Promise<void>;
  selectMessage: (messageId: string) => void;
  setActiveTab: (tab: InspectorTab) => void;
  openCitation: (messageId: string, kind: "sql" | "vector") => void;
  refreshHealth: () => Promise<void>;
  setIngestModalOpen: (open: boolean) => void;
  clearChat: () => void;
}

function makeId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

function defaultTabForTrace(trace: ExecutionTrace): InspectorTab {
  if (trace.sql_trace) return "sql";
  if (trace.vector_chunks.length > 0) return "vector";
  return "latency";
}

export const useAgentStore = create<AgentStore>((set, get) => ({
  messages: [],
  selectedMessageId: null,
  activeTab: "sql",
  isStreaming: false,
  liveSteps: [],
  health: null,
  isIngestModalOpen: false,

  selectMessage: (messageId) => {
    const msg = get().messages.find((m) => m.id === messageId);
    set({
      selectedMessageId: messageId,
      activeTab: msg?.trace ? defaultTabForTrace(msg.trace) : get().activeTab,
    });
  },

  setActiveTab: (tab) => set({ activeTab: tab }),

  openCitation: (messageId, kind) =>
    set({
      selectedMessageId: messageId,
      activeTab: kind,
    }),

  setIngestModalOpen: (open) => set({ isIngestModalOpen: open }),

  clearChat: () =>
    set({
      messages: [],
      selectedMessageId: null,
      liveSteps: [],
      isStreaming: false,
    }),

  refreshHealth: async () => {
    try {
      const data = await fetchHealth();
      set({ health: data });
    } catch {
      set({
        health: {
          status: "degraded",
          services: {
            postgres: "unhealthy",
            qdrant: "unhealthy",
            redis: "unhealthy",
          },
        },
      });
    }
  },

  sendQuery: async (rawQuery: string) => {
    const query = rawQuery.trim();
    if (!query || get().isStreaming) return;

    const userMsg: ChatMessage = {
      id: makeId(),
      role: "user",
      content: query,
      timestamp: new Date().toISOString(),
    };

    const assistantId = makeId();
    const assistantMsg: ChatMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      timestamp: new Date().toISOString(),
      trace: null,
      error: null,
      isStreaming: true,
    };

    set((state) => ({
      messages: [...state.messages, userMsg, assistantMsg],
      selectedMessageId: assistantId,
      isStreaming: true,
      liveSteps: [],
    }));

    try {
      await streamQuery(query, {
        onStep: (step) => {
          set((state) => {
            const idx = state.liveSteps.findIndex((s) => s.node === step.node);
            const nextSteps = [...state.liveSteps];
            if (idx >= 0) {
              nextSteps[idx] = step;
            } else {
              nextSteps.push(step);
            }
            return { liveSteps: nextSteps };
          });
        },

        onTrace: (trace) => {
          set((state) => ({
            messages: state.messages.map((m) =>
              m.id === assistantId ? { ...m, trace } : m
            ),
            activeTab:
              state.selectedMessageId === assistantId
                ? defaultTabForTrace(trace)
                : state.activeTab,
          }));
        },

        onToken: (token) => {
          set((state) => ({
            messages: state.messages.map((m) =>
              m.id === assistantId
                ? { ...m, content: m.content + token.content }
                : m
            ),
          }));
        },

        onError: (err) => {
          set((state) => ({
            messages: state.messages.map((m) =>
              m.id === assistantId ? { ...m, error: err } : m
            ),
          }));
        },

        onDone: () => {
          set((state) => ({
            isStreaming: false,
            messages: state.messages.map((m) =>
              m.id === assistantId ? { ...m, isStreaming: false } : m
            ),
          }));
        },
      });
    } catch (err) {
      set((state) => ({
        isStreaming: false,
        messages: state.messages.map((m) =>
          m.id === assistantId
            ? {
                ...m,
                isStreaming: false,
                error: {
                  code: "NETWORK_ERROR",
                  message:
                    err instanceof Error ? err.message : "Connection error.",
                },
              }
            : m
        ),
      }));
    } finally {
      set((state) => ({
        isStreaming: false,
        messages: state.messages.map((m) =>
          m.id === assistantId ? { ...m, isStreaming: false } : m
        ),
      }));
    }
  },
}));
