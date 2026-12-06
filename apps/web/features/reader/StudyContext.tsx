"use client";

/**
 * Study state shared by the whole reader: highlights and notes, AI
 * explanations, the "Ask" conversation, the workspace, and the side panel.
 *
 * Paragraphs, the selection toolbar and the study panel all read and change
 * this state, so they stay in sync without reloading the page. Annotations are
 * saved on the AccessLayer server; the reading level and the workspace are
 * kept in this browser.
 */

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import { setPreference } from "@/lib/preferences";
import type { IRNode } from "@/lib/ir";
import type { Mention } from "@/lib/mentions";

import {
  type Annotation,
  type Answer,
  ApiError,
  type Explanation,
  type HighlightColor,
  type ReadingLevel,
  study,
} from "@/lib/api";

export type PanelTab = "insights" | "chat" | "notes" | "workspace";
export type ReaderView = "accessible" | "original" | "split";

export type ExplanationItem = {
  key: string;
  nodeId: string | null;
  quote: string | null;
  level: ReadingLevel;
  status: "loading" | "done" | "error";
  result?: Explanation;
  model?: string;
  error?: string;
};

export type ChatMessage = {
  role: "user" | "assistant";
  text: string;
  sources?: Answer["sources"];
  focus?: string | null;
  model?: string;
  error?: boolean;
};

export type AskFocus = { nodeId: string; quote: string | null } | null;

type StudyState = {
  documentId: string;
  aiAvailable: boolean;
  aiProvider: string | null;
  webSearchAvailable: boolean;

  annotations: Annotation[];
  highlight: (a: {
    nodeId: string;
    start: number;
    end: number;
    quote: string;
    color?: HighlightColor;
  }) => Promise<Annotation | null>;
  updateNote: (id: string, note: string) => Promise<void>;
  recolor: (id: string, color: HighlightColor) => Promise<void>;
  removeAnnotation: (id: string) => Promise<void>;
  editingId: string | null;
  setEditingId: (id: string | null) => void;

  level: ReadingLevel;
  setLevel: (level: ReadingLevel) => void;
  explanations: ExplanationItem[];
  explain: (nodeId: string | null, quote?: string | null) => void;

  chat: ChatMessage[];
  askFocus: AskFocus;
  setAskFocus: (focus: AskFocus) => void;
  ask: (question: string, webSearch: boolean) => Promise<void>;
  asking: boolean;

  workspace: string;
  setWorkspace: (text: string) => void;
  sendToWorkspace: (text: string) => void;

  panelOpen: boolean;
  tab: PanelTab;
  openPanel: (tab: PanelTab) => void;
  closePanel: () => void;

  /** Figures, tables and equations by id, for the Insights panel. */
  blocks: Record<string, IRNode>;
  mentions: Record<string, Mention[]>;
  /** The block the Insights panel is about (a figure, table or equation), if any. */
  selectedId: string | null;
  select: (nodeId: string | null) => void;

  view: ReaderView;
  setView: (view: ReaderView) => void;

  announce: (message: string) => void;
};

const StudyContext = createContext<StudyState | null>(null);

/** For small add-on buttons: null outside a provider, so they hide instead of crashing the page. */
export function useOptionalStudy(): StudyState | null {
  return useContext(StudyContext);
}

export function useStudy(): StudyState {
  const value = useContext(StudyContext);
  if (!value) throw new Error("useStudy must be used inside <StudyProvider>");
  return value;
}

const LEVEL_KEY = "accesslayer-reading-level";
const workspaceKey = (id: string) => `accesslayer-workspace-${id}`;

function message(err: unknown): string {
  return err instanceof ApiError ? err.message : "Something went wrong. Please try again.";
}

export function StudyProvider({
  documentId,
  initialAnnotations,
  aiAvailable,
  aiProvider,
  webSearchAvailable,
  blocks = {},
  mentions = {},
  children,
}: {
  blocks?: Record<string, IRNode>;
  mentions?: Record<string, Mention[]>;
  documentId: string;
  initialAnnotations: Annotation[];
  aiAvailable: boolean;
  aiProvider: string | null;
  webSearchAvailable: boolean;
  children: React.ReactNode;
}) {
  const [annotations, setAnnotations] = useState(initialAnnotations);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [level, setLevelState] = useState<ReadingLevel>("grade5");
  const [explanations, setExplanations] = useState<ExplanationItem[]>([]);
  const [chat, setChat] = useState<ChatMessage[]>([]);
  const [askFocus, setAskFocus] = useState<AskFocus>(null);
  const [asking, setAsking] = useState(false);
  const [workspace, setWorkspaceState] = useState("");
  const [panelOpen, setPanelOpen] = useState(false);
  const [tab, setTab] = useState<PanelTab>("insights");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [view, setView] = useState<ReaderView>("accessible");
  const [announcement, setAnnouncement] = useState("");
  const counter = useRef(0);

  // Restore browser-local state after hydration.
  useEffect(() => {
    const savedLevel = localStorage.getItem(LEVEL_KEY) as ReadingLevel | null;
    if (savedLevel) setLevelState(savedLevel);
    setWorkspaceState(localStorage.getItem(workspaceKey(documentId)) ?? "");
  }, [documentId]);

  const announce = useCallback((text: string) => {
    // Clear first so repeating the same message is announced again.
    setAnnouncement("");
    requestAnimationFrame(() => setAnnouncement(text));
  }, []);

  const setLevel = useCallback((value: ReadingLevel) => {
    setLevelState(value);
    try {
      localStorage.setItem(LEVEL_KEY, value);
    } catch {
      /* private browsing */
    }
  }, []);

  const setWorkspace = useCallback(
    (text: string) => {
      setWorkspaceState(text);
      try {
        localStorage.setItem(workspaceKey(documentId), text);
      } catch {
        /* private browsing */
      }
    },
    [documentId],
  );

  // On wide screens the panel sits beside the text and its visibility is a
  // saved preference; on smaller screens it is a sheet opened on demand.
  const openPanel = useCallback((next: PanelTab) => {
    setTab(next);
    setPanelOpen(true);
    if (document.documentElement.dataset.panel === "hide") setPreference("panel", "show");
  }, []);
  const closePanel = useCallback(() => {
    setPanelOpen(false);
    if (window.matchMedia("(min-width: 80rem)").matches) setPreference("panel", "hide");
  }, []);

  const select = useCallback(
    (nodeId: string | null) => {
      setSelectedId(nodeId);
      if (nodeId) openPanel("insights");
    },
    [openPanel],
  );

  const highlight: StudyState["highlight"] = useCallback(
    async ({ nodeId, start, end, quote, color = "yellow" }) => {
      try {
        const created = await study.createAnnotation(documentId, {
          node_id: nodeId,
          start,
          end,
          quote,
          color,
        });
        setAnnotations((all) => [...all, created]);
        announce("Highlighted.");
        return created;
      } catch (err) {
        announce(message(err));
        return null;
      }
    },
    [documentId, announce],
  );

  const updateNote = useCallback(
    async (id: string, note: string) => {
      try {
        const updated = await study.updateAnnotation(documentId, id, { note });
        setAnnotations((all) => all.map((a) => (a.id === id ? updated : a)));
        announce("Note saved.");
      } catch (err) {
        announce(message(err));
      }
    },
    [documentId, announce],
  );

  const recolor = useCallback(
    async (id: string, color: HighlightColor) => {
      try {
        const updated = await study.updateAnnotation(documentId, id, { color });
        setAnnotations((all) => all.map((a) => (a.id === id ? updated : a)));
      } catch (err) {
        announce(message(err));
      }
    },
    [documentId, announce],
  );

  const removeAnnotation = useCallback(
    async (id: string) => {
      try {
        await study.deleteAnnotation(documentId, id);
        setAnnotations((all) => all.filter((a) => a.id !== id));
        announce("Highlight removed.");
      } catch (err) {
        announce(message(err));
      }
    },
    [documentId, announce],
  );

  const explain = useCallback(
    (nodeId: string | null, quote: string | null = null) => {
      counter.current += 1;
      const key = `x${counter.current}`;
      const item: ExplanationItem = { key, nodeId, quote, level, status: "loading" };
      setExplanations((all) => [item, ...all]);
      setTab("insights");
      setPanelOpen(true);
      if (document.documentElement.dataset.panel === "hide") setPreference("panel", "show");
      announce("Explaining…");
      study
        .explain(documentId, {
          level,
          ...(nodeId ? { node_id: nodeId } : {}),
          ...(quote ? { quote } : {}),
        })
        .then((res) => {
          setExplanations((all) =>
            all.map((x) =>
              x.key === key ? { ...x, status: "done", result: res.output, model: res.model } : x,
            ),
          );
          announce("Explanation ready.");
        })
        .catch((err) => {
          setExplanations((all) =>
            all.map((x) => (x.key === key ? { ...x, status: "error", error: message(err) } : x)),
          );
          announce(message(err));
        });
    },
    [documentId, level, announce],
  );

  const ask = useCallback(
    async (question: string, webSearch: boolean) => {
      const history = chat
        .filter((m) => !m.error)
        .slice(-10)
        .map(({ role, text }) => ({ role, text }));
      const focus = askFocus;
      setChat((all) => [...all, { role: "user", text: question, focus: focus?.quote ?? null }]);
      setAsking(true);
      try {
        const res = await study.ask(documentId, {
          question,
          level,
          web_search: webSearch,
          history,
          ...(focus ? { node_id: focus.nodeId } : {}),
          ...(focus?.quote ? { quote: focus.quote } : {}),
        });
        setChat((all) => [
          ...all,
          { role: "assistant", text: res.output.text, sources: res.output.sources, model: res.model },
        ]);
        announce("Answer ready.");
      } catch (err) {
        setChat((all) => [...all, { role: "assistant", text: message(err), error: true }]);
        announce(message(err));
      } finally {
        setAsking(false);
      }
    },
    [chat, askFocus, documentId, level, announce],
  );

  const sendToWorkspace = useCallback(
    (text: string) => {
      setWorkspaceState((current) => {
        const next = current ? `${current.replace(/\s+$/, "")}\n${text}` : text;
        try {
          localStorage.setItem(workspaceKey(documentId), next);
        } catch {
          /* private browsing */
        }
        return next;
      });
      setTab("workspace");
      setPanelOpen(true);
      announce("Added to your workspace.");
    },
    [documentId, announce],
  );

  const value = useMemo<StudyState>(
    () => ({
      documentId,
      aiAvailable,
      aiProvider,
      webSearchAvailable,
      annotations,
      highlight,
      updateNote,
      recolor,
      removeAnnotation,
      editingId,
      setEditingId,
      level,
      setLevel,
      explanations,
      explain,
      chat,
      askFocus,
      setAskFocus,
      ask,
      asking,
      workspace,
      setWorkspace,
      sendToWorkspace,
      panelOpen,
      tab,
      openPanel,
      closePanel,
      blocks,
      mentions,
      selectedId,
      select,
      view,
      setView,
      announce,
    }),
    [
      documentId,
      aiAvailable,
      aiProvider,
      webSearchAvailable,
      annotations,
      highlight,
      updateNote,
      recolor,
      removeAnnotation,
      editingId,
      level,
      setLevel,
      explanations,
      explain,
      chat,
      askFocus,
      ask,
      asking,
      workspace,
      setWorkspace,
      sendToWorkspace,
      panelOpen,
      tab,
      openPanel,
      closePanel,
      blocks,
      mentions,
      selectedId,
      select,
      view,
      announce,
    ],
  );

  return (
    <StudyContext.Provider value={value}>
      {children}
      <p role="status" aria-live="polite" className="visually-hidden">
        {announcement}
      </p>
    </StudyContext.Provider>
  );
}
