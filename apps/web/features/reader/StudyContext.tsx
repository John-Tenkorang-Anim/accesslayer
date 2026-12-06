"use client";

/**
 * Study state shared by the whole reader: highlights and notes, AI
 * explanations, the "Ask" conversation, practice cards, the calculator, the
 * references, and the side panel.
 *
 * Paragraphs, the selection toolbar and the study panel all read and change
 * this state, so they stay in sync without reloading the page. Annotations are
 * saved on the AccessLayer server; the reading level, the calculator and the
 * practice cards are kept in this browser.
 */

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import { type Reference, type ReferenceIndex, indexReferences } from "@/lib/citations";
import type { IRNode } from "@/lib/ir";
import type { Mention } from "@/lib/mentions";
import { setPreference } from "@/lib/preferences";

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
export type WorkspaceTool = "practice" | "calculator";

/** A question-and-answer card for practice, kept in this browser. */
export type Card = {
  id: string;
  question: string;
  answer: string;
  /** The passage the answer comes from, if any. */
  nodeId: string | null;
  by: "you" | "ai";
  model?: string;
  /** Spaced review: box 1 comes back soonest; each "Got it" moves a card up. */
  box: number;
  due: number;
};
export type CardDraft = { question?: string; answer?: string; nodeId?: string | null };

export type Section = { id: string; title: string };

/** One small floating panel at a time: a citation's references, or a highlight's actions. */
export type Popover =
  | { kind: "citation"; keys: string[]; label: string; anchor: HTMLElement }
  | { kind: "highlight"; id: string; anchor: HTMLElement }
  | null;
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
  /** Remove several highlights at once (with their notes). */
  removeHighlights: (ids: string[]) => Promise<void>;
  /** A note about a passage or section, with nothing highlighted. */
  pinNote: (nodeId: string, note: string) => Promise<boolean>;
  editingId: string | null;
  setEditingId: (id: string | null) => void;

  level: ReadingLevel;
  setLevel: (level: ReadingLevel) => void;
  explanations: ExplanationItem[];
  explain: (nodeId: string | null, quote?: string | null) => void;

  chat: ChatMessage[];
  askFocus: AskFocus;
  setAskFocus: (focus: AskFocus) => void;
  ask: (question: string, webSearch: boolean, focus?: AskFocus) => Promise<void>;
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

  references: Reference[];
  referenceIndex: ReferenceIndex;
  citedIn: Record<string, string[]>;
  sections: Section[];
  sectionOf: Record<string, string>;
  popover: Popover;
  setPopover: (popover: Popover) => void;

  cards: Card[];
  addCards: (cards: Omit<Card, "id" | "box" | "due">[]) => void;
  reviewCard: (id: string, remembered: boolean) => void;
  deleteCard: (id: string) => void;
  cardDraft: CardDraft | null;
  draftCard: (draft: CardDraft) => void;
  clearDraft: () => void;
  workspaceTool: WorkspaceTool;
  setWorkspaceTool: (tool: WorkspaceTool) => void;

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
const cardsKey = (id: string) => `accesslayer-cards-${id}`;

/** Days until a card comes back, by box (1 = later today). */
const REVIEW_DAYS = [0, 0, 1, 3, 7, 16, 35];
const DAY = 24 * 60 * 60 * 1000;

function store(key: string, value: unknown) {
  try {
    localStorage.setItem(key, typeof value === "string" ? value : JSON.stringify(value));
  } catch {
    /* private browsing: kept for this visit only */
  }
}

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
  references = [],
  citedIn = {},
  sections = [],
  sectionOf = {},
  children,
}: {
  blocks?: Record<string, IRNode>;
  mentions?: Record<string, Mention[]>;
  references?: Reference[];
  citedIn?: Record<string, string[]>;
  sections?: Section[];
  sectionOf?: Record<string, string>;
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
  const [popover, setPopover] = useState<Popover>(null);
  const [cards, setCards] = useState<Card[]>([]);
  const [cardDraft, setCardDraft] = useState<CardDraft | null>(null);
  const [workspaceTool, setWorkspaceTool] = useState<WorkspaceTool>("practice");
  const counter = useRef(0);
  const referenceIndex = useMemo(() => indexReferences(references), [references]);

  // Restore browser-local state after hydration.
  useEffect(() => {
    const savedLevel = localStorage.getItem(LEVEL_KEY) as ReadingLevel | null;
    if (savedLevel) setLevelState(savedLevel);
    setWorkspaceState(localStorage.getItem(workspaceKey(documentId)) ?? "");
    try {
      setCards(JSON.parse(localStorage.getItem(cardsKey(documentId)) ?? "[]"));
    } catch {
      setCards([]);
    }
  }, [documentId]);

  const changeCards = useCallback(
    (change: (all: Card[]) => Card[]) => {
      setCards((all) => {
        const next = change(all);
        store(cardsKey(documentId), next);
        return next;
      });
    },
    [documentId],
  );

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
        announce("Removed.");
      } catch (err) {
        announce(message(err));
      }
    },
    [documentId, announce],
  );

  const removeHighlights = useCallback(
    async (ids: string[]) => {
      try {
        await Promise.all(ids.map((id) => study.deleteAnnotation(documentId, id)));
        setAnnotations((all) => all.filter((a) => !ids.includes(a.id)));
        announce(ids.length === 1 ? "Highlight removed." : `${ids.length} highlights removed.`);
      } catch (err) {
        announce(message(err));
      }
    },
    [documentId, announce],
  );

  const pinNote = useCallback(
    async (nodeId: string, note: string) => {
      try {
        const created = await study.createAnnotation(documentId, {
          node_id: nodeId,
          start: 0,
          end: 0,
          quote: "",
          note,
        });
        setAnnotations((all) => [...all, created]);
        announce("Note saved.");
        return true;
      } catch (err) {
        announce(message(err));
        return false;
      }
    },
    [documentId, announce],
  );

  const addCards = useCallback(
    (fresh: Omit<Card, "id" | "box" | "due">[]) => {
      const now = Date.now();
      changeCards((all) => [
        ...all,
        // New cards are due at once.
        ...fresh.map((c, i) => ({ ...c, id: `c${now.toString(36)}${i}`, box: 1, due: 0 })),
      ]);
      announce(fresh.length === 1 ? "Card added." : `${fresh.length} cards added.`);
    },
    [changeCards, announce],
  );

  const reviewCard = useCallback(
    (id: string, remembered: boolean) => {
      changeCards((all) =>
        all.map((c) => {
          if (c.id !== id) return c;
          const box = remembered ? Math.min(c.box + 1, REVIEW_DAYS.length - 1) : 1;
          return { ...c, box, due: Date.now() + REVIEW_DAYS[box] * DAY };
        }),
      );
    },
    [changeCards],
  );

  const deleteCard = useCallback(
    (id: string) => {
      changeCards((all) => all.filter((c) => c.id !== id));
      announce("Card deleted.");
    },
    [changeCards, announce],
  );

  const draftCard = useCallback(
    (draft: CardDraft) => {
      setCardDraft(draft);
      setWorkspaceTool("practice");
      openPanel("workspace");
    },
    [openPanel],
  );
  const clearDraft = useCallback(() => setCardDraft(null), []);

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
    async (question: string, webSearch: boolean, focusOverride?: AskFocus) => {
      const history = chat
        .filter((m) => !m.error)
        .slice(-10)
        .map(({ role, text }) => ({ role, text }));
      // A block can ask about something of its own (e.g. edited code) without
      // the person choosing it first.
      const focus = focusOverride !== undefined ? focusOverride : askFocus;
      if (focusOverride !== undefined) setAskFocus(focusOverride);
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
      removeHighlights,
      pinNote,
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
      references,
      referenceIndex,
      citedIn,
      sections,
      sectionOf,
      popover,
      setPopover,
      cards,
      addCards,
      reviewCard,
      deleteCard,
      cardDraft,
      draftCard,
      clearDraft,
      workspaceTool,
      setWorkspaceTool,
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
      removeHighlights,
      pinNote,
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
      references,
      referenceIndex,
      citedIn,
      sections,
      sectionOf,
      popover,
      cards,
      addCards,
      reviewCard,
      deleteCard,
      cardDraft,
      draftCard,
      clearDraft,
      workspaceTool,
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
