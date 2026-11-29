"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { sendChatMessage } from "@/lib/api";
import {
  createThread,
  createTurnId,
  loadThreads,
  saveThreads,
  titleFromQuery,
  type Thread,
} from "@/lib/threads";

export function useThreadStore(workspaceId: string) {
  const [threads, setThreads] = useState<Thread[] | null>(null);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  const threadsRef = useRef<Thread[] | null>(null);
  const requestControllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    threadsRef.current = threads;
  }, [threads]);

  useEffect(() => {
    const stored = loadThreads();
    // Browser-only local-storage hydration.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setThreads(stored);
    setActiveThreadId(stored[0]?.id ?? null);
  }, []);

  useEffect(() => {
    if (threads === null) return;
    saveThreads(threads);
  }, [threads]);

  const visibleThreads = useMemo(
    () =>
      (threads ?? [])
        .filter((thread) => thread.workspaceId === workspaceId)
        .sort((left, right) => right.updatedAt - left.updatedAt),
    [threads, workspaceId],
  );

  const activeThread = useMemo(
    () => visibleThreads.find((thread) => thread.id === activeThreadId) ?? null,
    [visibleThreads, activeThreadId],
  );

  useEffect(() => {
    if (threads === null || activeThread) return;
    const existing = threads.find((thread) => thread.workspaceId === workspaceId);
    if (existing) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setActiveThreadId(existing.id);
      return;
    }
    const fresh = createThread(workspaceId);
    setThreads((current) => [fresh, ...(current ?? [])]);
    setActiveThreadId(fresh.id);
  }, [threads, activeThread, workspaceId]);

  const updateThread = useCallback(
    (threadId: string, updater: (thread: Thread) => Thread) => {
      setThreads((current) =>
        current
          ? current.map((thread) =>
              thread.id === threadId ? updater(thread) : thread,
            )
          : current,
      );
    },
    [],
  );

  const startNewThread = useCallback(() => {
    const current = threadsRef.current ?? [];
    const reusable = current.find(
      (thread) => thread.workspaceId === workspaceId && thread.turns.length === 0,
    );
    if (reusable) {
      setActiveThreadId(reusable.id);
      return;
    }

    const fresh = createThread(workspaceId);
    setThreads((existing) => [fresh, ...(existing ?? [])]);
    setActiveThreadId(fresh.id);
  }, [workspaceId]);

  const selectThread = useCallback((threadId: string) => {
    setActiveThreadId(threadId);
  }, []);

  const stopResponse = useCallback(() => {
    requestControllerRef.current?.abort();
  }, []);

  const requestAnswer = useCallback(
    async (threadId: string, query: string) => {
      const controller = new AbortController();
      requestControllerRef.current = controller;
      setSending(true);
      try {
        const response = await sendChatMessage(
          workspaceId,
          threadId,
          query,
          controller.signal,
        );
        updateThread(threadId, (thread) => ({
          ...thread,
          turns: [
            ...thread.turns,
            {
              id: createTurnId(),
              role: "assistant",
              text: response.answer,
              meta: response,
            },
          ],
          updatedAt: Date.now(),
        }));
        return true;
      } catch (error) {
        const message = controller.signal.aborted
          ? "Response stopped."
          : error instanceof Error
            ? error.message
            : "The request could not be completed.";
        updateThread(threadId, (thread) => ({
          ...thread,
          turns: [
            ...thread.turns,
            {
              id: createTurnId(),
              role: "error",
              text: message,
            },
          ],
          updatedAt: Date.now(),
        }));
        return false;
      } finally {
        if (requestControllerRef.current === controller) {
          requestControllerRef.current = null;
          setSending(false);
        }
      }
    },
    [updateThread, workspaceId],
  );

  const send = useCallback(
    async (query: string) => {
      const trimmed = query.trim();
      if (!trimmed || sending) return false;

      const thread = (threadsRef.current ?? []).find(
        (candidate) => candidate.id === activeThreadId,
      );
      if (!thread) return false;

      updateThread(thread.id, (current) => ({
        ...current,
        title:
          current.turns.length === 0
            ? titleFromQuery(trimmed)
            : current.title,
        turns: [
          ...current.turns,
          { id: createTurnId(), role: "user", text: trimmed },
        ],
        updatedAt: Date.now(),
      }));

      return requestAnswer(thread.id, trimmed);
    },
    [activeThreadId, requestAnswer, sending, updateThread],
  );

  const retryLast = useCallback(async () => {
    if (sending) return;
    const thread = (threadsRef.current ?? []).find(
      (candidate) => candidate.id === activeThreadId,
    );
    if (!thread) return;

    const lastUserTurn = [...thread.turns]
      .reverse()
      .find((turn) => turn.role === "user");
    if (!lastUserTurn) return;

    updateThread(thread.id, (current) => ({
      ...current,
      turns: current.turns.filter(
        (turn, index) =>
          !(turn.role === "error" && index === current.turns.length - 1),
      ),
      updatedAt: Date.now(),
    }));

    await requestAnswer(thread.id, lastUserTurn.text);
  }, [activeThreadId, requestAnswer, sending, updateThread]);

  const deleteThread = useCallback(
    (threadId: string) => {
      const current = threadsRef.current ?? [];
      const thread = current.find((candidate) => candidate.id === threadId);
      if (!thread) return;

      if (threadId === activeThreadId) stopResponse();

      const remaining = current.filter((candidate) => candidate.id !== threadId);
      const nextThread = remaining
        .filter((candidate) => candidate.workspaceId === workspaceId)
        .sort((left, right) => right.updatedAt - left.updatedAt)[0];

      setThreads(remaining);
      setActiveThreadId(nextThread?.id ?? null);
    },
    [activeThreadId, stopResponse, workspaceId],
  );

  return {
    hydrated: threads !== null,
    threads: visibleThreads,
    activeThread,
    activeThreadId: activeThread?.id ?? null,
    sending,
    startNewThread,
    selectThread,
    send,
    retryLast,
    stopResponse,
    deleteThread,
  };
}
