import { useEffect, useRef, useState, type ChangeEvent, type DragEvent } from "react";
import CadmIaLogo from "../../components/CadmIaLogo";
import { useAuth } from "../../../application/auth/useAuth";
import { useJoignable } from "../../../application/horsLigne";
import { useI18n } from "../../../application/i18n";
import { can } from "../../../domain/auth";
import {
  deleteAssistantConversation,
  deleteAssistantDocument,
  getAssistantConversation,
  getAssistantDocumentStatus,
  listAssistantConversations,
  listAssistantDocuments,
  renameAssistantConversation,
  uploadAssistantDocument,
  type AssistantDocument,
  type AssistantDocumentStatus,
  type AssistantPreviewChunk,
  type ConversationSummary,
} from "../../../data/assistantApi";
import {
  askAssistantStreamComplet,
  chercherTextesOfficiels,
  masquerTelephones,
  SOURCE_BASE,
  type ArticleOfficiel,
  type OrigineReponse,
  type ReponseComplete,
} from "../../../data/assistantBaseApi";
import ArticlesTrouves from "../../components/assistant/ArticlesTrouves";
import { articlesTrouves } from "../../components/assistant/articles";
import ContenuReponse from "../../components/assistant/ContenuReponse";
import DicteeAssistant from "../../components/assistant/DicteeAssistant";
import SuggestionsAssistant from "../../components/assistant/SuggestionsAssistant";
import "./AssistantPage.css";

type Message = {
  role: "assistant" | "user";
  text: string;
  sources?: string[];
  stopped?: boolean;
  streaming?: boolean;
  /** Suite 6 : d'où vient la réponse, blocs d'une réponse des données, message enregistré, choix pris. */
  origine?: OrigineReponse;
  complet?: ReponseComplete;
  messageId?: number | null;
  choixPris?: string | null;
  /** Articles des textes officiels, cherchés une fois la réponse finie. */
  articles?: ArticleOfficiel[];
};

type UploadState = {
  documentId: number;
  source: string;
  status: AssistantDocumentStatus["status"];
  error?: string | null;
  chunksCount: number;
  preview: AssistantPreviewChunk[];
};

type AssistantPageProps = {
  /** Ferme l'assistant lorsqu'il est affiché dans une fenêtre modale. */
  onClose?: () => void;
};

function cleanSourceNames(rawSources?: string[]): string[] {
  if (!rawSources || rawSources.length === 0) return [];
  const seen = new Set<string>();
  const cleaned: string[] = [];
  for (const item of rawSources) {
    const name = item.replace(/\s*§\d+$/, "").trim();
    if (name && !seen.has(name)) {
      seen.add(name);
      cleaned.push(name);
    }
  }
  return cleaned;
}

function fileExtension(filename: string): string {
  const dot = filename.lastIndexOf(".");
  return dot >= 0 ? filename.slice(dot + 1).toUpperCase() : "DOC";
}

function detectTextDir(text: string): "rtl" | "ltr" {
  const arabic = (text.match(/[\u0600-\u06FF]/g) ?? []).length;
  if (arabic === 0) return "ltr";
  const latin = (text.match(/[A-Za-zÀ-ÿ]/g) ?? []).length;
  return arabic >= latin ? "rtl" : "ltr";
}

function renderInlineBold(line: string) {
  const parts = line.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
      <strong key={idx}>{part.slice(2, -2)}</strong>
    ) : (
      <span key={idx}>{part}</span>
    )
  );
}

/** Numéros internes des morceaux indexés (« §1608 ») : jamais montrés, ce ne sont pas des articles. */
function sansNumerosInternes(texte: string): string {
  return texte.replace(/[ \t]*§[ \t]*\d+/g, "");
}

function FormattedMessage({ text: brut }: { text: string }) {
  const text = sansNumerosInternes(brut);
  const dir = detectTextDir(text);
  const lines = text.split(/\r?\n/);
  const blocks: Array<{ kind: "p" | "ul"; items: string[] }> = [];

  for (const raw of lines) {
    const line = raw.trimEnd();
    const bulletMatch = line.match(/^\s*(?:[-•*]|\d+\.)\s+(.*)$/);
    if (bulletMatch) {
      const last = blocks[blocks.length - 1];
      if (last && last.kind === "ul") {
        last.items.push(bulletMatch[1]);
      } else {
        blocks.push({ kind: "ul", items: [bulletMatch[1]] });
      }
    } else if (line.trim() === "") {
      blocks.push({ kind: "p", items: [] });
    } else {
      const last = blocks[blocks.length - 1];
      if (last && last.kind === "p" && last.items.length > 0) {
        last.items.push(line);
      } else {
        blocks.push({ kind: "p", items: [line] });
      }
    }
  }

  return (
    <div className="assistant-message-body" dir={dir}>
      {blocks.map((block, bIdx) => {
        if (block.kind === "ul") {
          return (
            <ul key={bIdx} className="assistant-msg-list">
              {block.items.map((item, iIdx) => (
                <li key={iIdx}>{renderInlineBold(item)}</li>
              ))}
            </ul>
          );
        }
        if (block.items.length === 0) return null;
        return (
          <p key={bIdx}>
            {block.items.map((line, lIdx) => (
              <span key={lIdx}>
                {lIdx > 0 && <br />}
                {renderInlineBold(line)}
              </span>
            ))}
          </p>
        );
      })}
    </div>
  );
}

export default function AssistantPage({ onClose }: AssistantPageProps) {
  const { t, lang } = useI18n();
  // Suite 10 (lot A, P2) : l'état affiché suit le réseau réel (avant : « En ligne » écrit en dur).
  const joignable = useJoignable();
  const { user } = useAuth();
  const canManageDocs = can(user, "assistant:documents_gerer");

  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);

  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<number | null>(null);
  const [historySearch, setHistorySearch] = useState("");
  const [editingConvId, setEditingConvId] = useState<number | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [sidebarTab, setSidebarTab] = useState<"chats" | "docs">("chats");
  const [copiedIndex, setCopiedIndex] = useState<number | null>(null);

  const [documents, setDocuments] = useState<AssistantDocument[]>([]);
  const [selectedSources, setSelectedSources] = useState<string[]>([]);
  const [docsLoading, setDocsLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [uploadNotice, setUploadNotice] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [uploadState, setUploadState] = useState<UploadState | null>(null);

  const scrollRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  // Numéro de la requête en cours : une réponse qui n'est plus la dernière est ignorée.
  const requestRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const mountedRef = useRef(true);
  const pollTimerRef = useRef<number | null>(null);
  const activeUploadRef = useRef<number | null>(null);

  // Si on quitte la page, la réponse en attente est ignorée.
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      requestRef.current += 1;
      abortRef.current?.abort();
      abortRef.current = null;
      mountedRef.current = false;
      if (pollTimerRef.current !== null) window.clearTimeout(pollTimerRef.current);
    };
  }, []);

  // Charge l'historique des conversations de l'utilisateur connecté.
  useEffect(() => {
    if (!user) {
      setConversations([]);
      setActiveConversationId(null);
      return;
    }
    let alive = true;
    listAssistantConversations()
      .then((items) => {
        if (alive) setConversations(items);
      })
      .catch(() => {
        // Silencieux si le backend redémarre.
      });
    return () => {
      alive = false;
    };
  }, [user]);

  // Charge uniquement les documents ajoutés par le rôle courant (les docs système restent en arrière-plan).
  useEffect(() => {
    if (!user || !canManageDocs) {
      setDocuments([]);
      setSelectedSources([]);
      return;
    }
    let alive = true;
    setDocsLoading(true);
    listAssistantDocuments()
      .then((docs) => {
        if (!alive) return;
        setDocuments(docs);
        setSelectedSources(docs.map((d) => d.source));
      })
      .catch(() => {
        // Silencieux si le service IA démarre encore.
      })
      .finally(() => {
        if (alive) setDocsLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [user, canManageDocs]);

  // Un document encore en cours d'indexation côté IA : on rafraîchit son statut
  // dans la liste jusqu'à ce qu'il passe à « pret » ou « erreur ».
  useEffect(() => {
    if (!canManageDocs || !documents.some((doc) => doc.status === "en_cours")) return;
    const timer = window.setInterval(() => {
      listAssistantDocuments()
        .then((docs) => {
          if (!mountedRef.current) return;
          setDocuments(docs);
          setSelectedSources((prev) => {
            const available = new Set(docs.map((doc) => doc.source));
            return prev.filter((source) => available.has(source));
          });
        })
        .catch(() => {
          // Le service IA peut redémarrer : le prochain tick réessaiera.
        });
    }, 3000);
    return () => window.clearInterval(timer);
  }, [documents, canManageDocs]);

  // Garde le dernier message visible : seule la zone de messages défile.
  useEffect(() => {
    const el = scrollRef.current;
    if (!el || messages.length === 0) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollTo({ top: el.scrollHeight, behavior: reduce ? "auto" : "smooth" });
  }, [messages, loading]);

  // Le champ de saisie grandit avec le texte (jusqu'à 160 px, puis il défile).
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [question]);

  function toggleSource(source: string) {
    setSelectedSources((prev) =>
      prev.includes(source) ? prev.filter((s) => s !== source) : [...prev, source]
    );
  }

  function toggleAllSources() {
    if (selectedSources.length === documents.length) {
      setSelectedSources([]);
    } else {
      setSelectedSources(documents.map((d) => d.source));
    }
  }

  // Efface automatiquement la notification de succès après 4 secondes.
  useEffect(() => {
    if (!uploadNotice || uploadNotice.kind !== "ok") return;
    const timer = window.setTimeout(() => setUploadNotice(null), 4000);
    return () => window.clearTimeout(timer);
  }, [uploadNotice]);

  async function pollIngestion(documentId: number, source: string) {
    if (activeUploadRef.current !== documentId) return;
    try {
      const status = await getAssistantDocumentStatus(documentId);
      if (!mountedRef.current || activeUploadRef.current !== documentId) return;
      setUploadState({
        documentId: status.document_id,
        source: status.source,
        status: status.status,
        error: status.error,
        chunksCount: status.chunks_count,
        preview: status.preview ?? [],
      });

      if (status.status === "en_cours") {
        pollTimerRef.current = window.setTimeout(
          () => void pollIngestion(documentId, source),
          1500
        );
        return;
      }

      const docs = await listAssistantDocuments();
      if (!mountedRef.current || activeUploadRef.current !== documentId) return;
      setDocuments(docs);
      if (status.status === "pret") {
        setSelectedSources((prev) =>
          prev.includes(source) ? prev : [...prev, source]
        );
        setUploadNotice({
          kind: "ok",
          text: t("assistant.uploadSuccess", { name: source }),
        });
      }
    } catch (err) {
      if (!mountedRef.current || activeUploadRef.current !== documentId) return;
      const message =
        err instanceof Error && err.message ? err.message : t("assistant.uploadError");
      setUploadState((prev) =>
        prev && prev.documentId === documentId
          ? { ...prev, status: "erreur", error: message }
          : prev
      );
    }
  }

  async function uploadSingleFile(file: File) {
    if (uploading) return;
    setUploading(true);
    setUploadNotice(null);
    setUploadState(null);
    // Invalide toute interrogation encore en vol du fichier précédent.
    activeUploadRef.current = null;
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    try {
      const uploaded = await uploadAssistantDocument(file);
      if (!mountedRef.current) return;
      activeUploadRef.current = uploaded.document_id;
      setUploadState({
        documentId: uploaded.document_id,
        source: uploaded.source,
        status: uploaded.status,
        chunksCount: uploaded.chunks_count,
        preview: [],
      });
      // Le document apparaît immédiatement dans la liste avec le statut « en_cours ».
      void listAssistantDocuments()
        .then((docs) => {
          if (mountedRef.current) setDocuments(docs);
        })
        .catch(() => {
          // Le statut détaillé reste disponible via l'interrogation ci-dessous.
        });
      pollTimerRef.current = window.setTimeout(
        () => void pollIngestion(uploaded.document_id, uploaded.source),
        800
      );
    } catch (err) {
      setUploadNotice({
        kind: "err",
        text: err instanceof Error && err.message ? err.message : t("assistant.uploadError"),
      });
    } finally {
      setUploading(false);
    }
  }

  async function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file) await uploadSingleFile(file);
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragActive(false);
    const file = event.dataTransfer.files?.[0];
    if (file) void uploadSingleFile(file);
  }

  async function handleDeleteSource(source: string) {
    try {
      await deleteAssistantDocument(source);
      setDocuments((prev) => prev.filter((d) => d.source !== source));
      setSelectedSources((prev) => prev.filter((s) => s !== source));
      setUploadNotice(null);
      setUploadState((prev) => (prev?.source === source ? null : prev));
      if (uploadState?.source === source) {
        activeUploadRef.current = null;
        if (pollTimerRef.current !== null) {
          window.clearTimeout(pollTimerRef.current);
          pollTimerRef.current = null;
        }
      }
    } catch (err) {
      setUploadNotice({
        kind: "err",
        text: err instanceof Error && err.message ? err.message : t("assistant.uploadError"),
      });
    }
  }

  async function openConversation(conversationId: number) {
    if (loading) stopGeneration();
    try {
      const detail = await getAssistantConversation(conversationId);
      if (!mountedRef.current) return;
      requestRef.current += 1;
      setActiveConversationId(detail.id);
      setMessages(
        detail.messages.map((m) => {
          const clean = cleanSourceNames(m.sources);
          return {
            role: m.role,
            text: m.contenu,
            sources: clean.length > 0 ? clean : undefined,
            origine: (m.sources ?? []).includes(SOURCE_BASE) ? ("base" as const) : ("documents" as const),
            messageId: m.id,
          };
        })
      );
      setLoading(false);
    } catch {
      // Ignore si la conversation n'existe plus.
    }
  }

  async function handleDeleteConversation(conversationId: number) {
    try {
      await deleteAssistantConversation(conversationId);
      setConversations((prev) => prev.filter((c) => c.id !== conversationId));
      if (activeConversationId === conversationId) {
        startNewChat();
      }
    } catch {
      // Silencieux.
    }
  }

  async function saveConversationTitle(conversationId: number) {
    const trimmed = editingTitle.trim();
    setEditingConvId(null);
    if (!trimmed) return;
    try {
      const updated = await renameAssistantConversation(conversationId, trimmed);
      setConversations((prev) =>
        prev.map((c) => (c.id === conversationId ? { ...c, titre: updated.titre } : c))
      );
    } catch {
      // Silencieux.
    }
  }

  function exportConversation() {
    if (messages.length === 0) return;
    const lines = messages.map((m) => {
      const author = m.role === "user" ? t("assistant.you") : t("assistant.bot");
      const src =
        m.sources && m.sources.length > 0 ? `\n\n_${t("assistant.sources")} ${m.sources.join(", ")}_` : "";
      return `### ${author}\n\n${masquerTelephones(sansNumerosInternes(m.text), t("s6.numeroMasque"))}${src}`;
    });
    const blob = new Blob([lines.join("\n\n---\n\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `cadm-assistant-${new Date().toISOString().slice(0, 10)}.md`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function copyMessage(index: number, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedIndex(index);
      window.setTimeout(() => {
        setCopiedIndex((curr) => (curr === index ? null : curr));
      }, 2000);
    } catch {
      // Presse-papiers indisponible.
    }
  }

  async function runAssistantQuery(value: string, baseMessages: Message[], choix?: string) {
    const id = ++requestRef.current;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    const history = baseMessages
      .filter((m) => !m.stopped)
      .slice(-6)
      .map((message) => ({
        role: message.role,
        content: message.text,
      }));

    setMessages([
      ...baseMessages,
      { role: "user", text: value },
      { role: "assistant", text: "", streaming: true },
    ]);
    setLoading(true);

    const sourcesFilter = canManageDocs ? selectedSources : undefined;

    try {
      const res = await askAssistantStreamComplet({
        question: value,
        choix,
        langue: lang === "ar" ? "ar" : "fr",
        k: 6,
        sources: sourcesFilter,
        history,
        signal: controller.signal,
        conversationId: activeConversationId,
        onToken: (chunk) => {
          if (id !== requestRef.current) return;
          setMessages((prev) => {
            if (prev.length === 0) return prev;
            const next = [...prev];
            const last = next[next.length - 1];
            if (last.role === "assistant") {
              next[next.length - 1] = { ...last, text: last.text + chunk };
            }
            return next;
          });
        },
      });
      if (id !== requestRef.current) return;
      const articles = res.origine === "documents" ? await chercherTextesOfficiels(value).catch(() => []) : [];
      if (id !== requestRef.current) return;
      const clean = cleanSourceNames(res.sources);
      setMessages((prev) => {
        if (prev.length === 0) return prev;
        const next = [...prev];
        const last = next[next.length - 1];
        if (last.role === "assistant") {
          next[next.length - 1] = {
            role: "assistant",
            text: res.reponse || last.text,
            sources: clean.length > 0 ? clean : undefined,
            streaming: false,
            origine: res.origine,
            complet: res,
            messageId: res.message_id,
            articles,
          };
        }
        return next;
      });
      if (res.conversation_id) {
        setActiveConversationId(res.conversation_id);
      }
      void listAssistantConversations()
        .then((items) => {
          if (mountedRef.current) setConversations(items);
        })
        .catch(() => {});
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      if (id !== requestRef.current) return;
      setMessages((prev) => {
        if (prev.length === 0) return prev;
        const next = [...prev];
        const last = next[next.length - 1];
        if (last.role === "assistant") {
          next[next.length - 1] = { role: "assistant", text: t("assistant.error"), streaming: false };
        }
        return next;
      });
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
      if (id === requestRef.current) {
        setLoading(false);
      }
    }
  }

  async function sendMessage(overrideText?: string) {
    const value = (overrideText ?? question).trim();
    if (!value || loading) return;
    if (!overrideText) setQuestion("");
    await runAssistantQuery(value, messages);
  }

  /** Suite 6 : un choix sous une réponse des données devient la question suivante. */
  async function choisir(index: number, id: string, libelle: string) {
    if (loading) return;
    const base = messages.map((m, i) => (i === index ? { ...m, choixPris: id } : m));
    await runAssistantQuery(libelle, base, id);
  }

  async function regenerateLast() {
    if (loading || messages.length < 2) return;
    const lastUserIdx = [...messages].reverse().findIndex((m) => m.role === "user");
    if (lastUserIdx < 0) return;
    const realIdx = messages.length - 1 - lastUserIdx;
    const lastQuestion = messages[realIdx].text;
    const prior = messages.slice(0, realIdx);
    await runAssistantQuery(lastQuestion, prior);
  }

  function stopGeneration() {
    if (!loading) return;
    requestRef.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
    setLoading(false);
    setMessages((prev) => {
      if (prev.length === 0) return prev;
      const next = [...prev];
      const last = next[next.length - 1];
      if (last.role === "assistant" && last.streaming) {
        next[next.length - 1] = {
          role: "assistant",
          text: last.text.trim() ? last.text : t("assistant.stopped"),
          stopped: !last.text.trim(),
          streaming: false,
        };
      }
      return next;
    });
  }

  function startNewChat() {
    requestRef.current += 1; // ignore la réponse encore en attente
    abortRef.current?.abort();
    abortRef.current = null;
    setActiveConversationId(null);
    setMessages([]);
    setQuestion("");
    setLoading(false);
    window.setTimeout(() => textareaRef.current?.focus(), 0);
  }

  const filteredConversations = historySearch.trim()
    ? conversations.filter((c) =>
        c.titre.toLowerCase().includes(historySearch.trim().toLowerCase())
      )
    : conversations;

  const historySection = (
    <div className="assistant-history-section">
      <div className="assistant-sources-header">
        <span className="assistant-sidebar-label">{t("assistant.historyTitle")}</span>
      </div>
      {conversations.length > 3 && (
        <input
          type="search"
          className="assistant-history-search"
          value={historySearch}
          onChange={(e) => setHistorySearch(e.target.value)}
          placeholder={t("assistant.historySearch")}
          aria-label={t("assistant.historySearch")}
        />
      )}
      <div className="assistant-history-list">
        {filteredConversations.length === 0 ? (
          <div className="assistant-sources-empty">{t("assistant.historyEmpty")}</div>
        ) : (
          filteredConversations.map((conv) => {
            const active = conv.id === activeConversationId;
            return (
              <div
                key={conv.id}
                className={`assistant-history-item${active ? " is-active" : ""}`}
              >
                {editingConvId === conv.id ? (
                  <input
                    type="text"
                    className="assistant-history-rename-input"
                    value={editingTitle}
                    autoFocus
                    onChange={(e) => setEditingTitle(e.target.value)}
                    onBlur={() => void saveConversationTitle(conv.id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") void saveConversationTitle(conv.id);
                      if (e.key === "Escape") setEditingConvId(null);
                    }}
                  />
                ) : (
                  <>
                    <button
                      type="button"
                      className="assistant-history-btn"
                      onClick={() => void openConversation(conv.id)}
                      title={conv.titre}
                    >
                      <svg
                        width="14"
                        height="14"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="2"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        aria-hidden="true"
                      >
                        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
                      </svg>
                      <span className="assistant-history-title" dir={detectTextDir(conv.titre)}>
                        {conv.titre}
                      </span>
                    </button>
                    <button
                      type="button"
                      className="assistant-history-rename"
                      title={t("assistant.renameChat")}
                      aria-label={t("assistant.renameChat")}
                      onClick={() => {
                        setEditingConvId(conv.id);
                        setEditingTitle(conv.titre);
                      }}
                    >
                      <svg
                        width="12"
                        height="12"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="2"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        aria-hidden="true"
                      >
                        <path d="M12 20h9" />
                        <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
                      </svg>
                    </button>
                    <button
                      type="button"
                      className="assistant-history-delete"
                      title={t("assistant.deleteChat")}
                      aria-label={t("assistant.deleteChat")}
                      onClick={() => void handleDeleteConversation(conv.id)}
                    >
                      <svg
                        width="13"
                        height="13"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="2"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        aria-hidden="true"
                      >
                        <polyline points="3 6 5 6 21 6" />
                        <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
                      </svg>
                    </button>
                  </>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );

  return (
    <main className={`assistant-page${onClose ? " assistant-page--popup" : ""}`}>
      <aside className="assistant-sidebar">
        <div className="assistant-side-title">
          <CadmIaLogo size={42} />
          <div>
            <strong>CADM IA</strong>
            <small>{t("assistant.crisis")}</small>
          </div>
        </div>
        <button type="button" className="assistant-new-chat" onClick={startNewChat}>
          <span aria-hidden="true">＋</span> {t("assistant.newChat")}
        </button>

        {canManageDocs && (
          <div className="assistant-sidebar-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={sidebarTab === "chats"}
              className={`assistant-sidebar-tab${sidebarTab === "chats" ? " is-active" : ""}`}
              onClick={() => setSidebarTab("chats")}
            >
              {t("assistant.tabChats")}
              {conversations.length > 0 && <span className="assistant-tab-badge">{conversations.length}</span>}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={sidebarTab === "docs"}
              className={`assistant-sidebar-tab${sidebarTab === "docs" ? " is-active" : ""}`}
              onClick={() => setSidebarTab("docs")}
            >
              {t("assistant.tabDocs")}
              {documents.length > 0 && <span className="assistant-tab-badge">{documents.length}</span>}
            </button>
          </div>
        )}

        {canManageDocs ? (
          sidebarTab === "chats" ? (
            historySection
          ) : (
            <>
              <div className="assistant-sources-header">
              <span className="assistant-sidebar-label">
                {t("assistant.sourcesPanel")}
              </span>
              {documents.length > 0 && (
                <button
                  type="button"
                  className="assistant-sources-toggle"
                  onClick={toggleAllSources}
                >
                  {selectedSources.length === documents.length
                    ? t("assistant.unselectAll")
                    : t("assistant.selectAll")}
                </button>
              )}
            </div>

            <div
              className={`assistant-upload-box${dragActive ? " is-drag" : ""}`}
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={handleDrop}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.docx,.doc,.txt,.md,.xlsx"
                hidden
                onChange={(e) => void handleFileChange(e)}
              />
              <button
                type="button"
                className="assistant-upload-btn"
                disabled={uploading}
                onClick={() => fileInputRef.current?.click()}
              >
                <svg
                  width="16"
                  height="16"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                  <polyline points="17 8 12 3 7 8" />
                  <line x1="12" y1="3" x2="12" y2="15" />
                </svg>
                {uploading ? t("assistant.uploading") : t("assistant.addSource")}
              </button>
              <span className="assistant-upload-hint">{t("assistant.dropHint")}</span>
              {uploadState && (
                <div className={`assistant-ingest is-${uploadState.status}`}>
                  <div className="assistant-ingest-head">
                    <span className="assistant-ingest-label">
                      {uploadState.status === "en_cours" && t("assistant.statusProcessing")}
                      {uploadState.status === "pret" &&
                        t("assistant.statusReady", { count: uploadState.chunksCount })}
                      {uploadState.status === "erreur" && t("assistant.statusError")}
                    </span>
                    <span className="assistant-ingest-file" title={uploadState.source}>
                      {uploadState.source}
                    </span>
                  </div>

                  {uploadState.status === "en_cours" && (
                    <>
                      <div
                        className="assistant-progress"
                        role="progressbar"
                        aria-valuetext={t("assistant.statusProcessing")}
                      >
                        <i />
                      </div>
                      <p className="assistant-ingest-hint">
                        {t("assistant.progressHint")}
                      </p>
                    </>
                  )}

                  {uploadState.status === "erreur" && (
                    <p className="assistant-ingest-error">
                      {uploadState.error || t("assistant.uploadError")}
                    </p>
                  )}

                  {uploadState.status === "pret" && uploadState.preview.length > 0 && (
                    <details className="assistant-preview">
                      <summary>
                        {t("assistant.previewTitle", {
                          count: uploadState.preview.length,
                        })}
                      </summary>
                      <ol>
                        {uploadState.preview.map((chunk) => (
                          <li key={chunk.chunk_index}>
                            <span className="assistant-preview-meta">
                              {chunk.type === "row" ? "row" : "text"}
                              {chunk.section ? ` · ${chunk.section}` : ""}
                            </span>
                            <p>{chunk.text}</p>
                          </li>
                        ))}
                      </ol>
                    </details>
                  )}
                </div>
              )}
              {uploadNotice && (
                <div className={`assistant-upload-notice ${uploadNotice.kind}`}>
                  {uploadNotice.text}
                </div>
              )}
            </div>

            <div className="assistant-sources-list">
              {docsLoading && documents.length === 0 ? (
                <div className="assistant-sources-empty">…</div>
              ) : documents.length === 0 ? (
                <div className="assistant-sources-empty">{t("assistant.noSources")}</div>
              ) : (
                documents.map((doc) => {
                  const checked = selectedSources.includes(doc.source);
                  const ext = fileExtension(doc.source);
                  return (
                    <div
                      key={doc.source}
                      className={`assistant-source-item${checked ? " is-checked" : ""}`}
                    >
                      <label className="assistant-source-check">
                        <input
                          type="checkbox"
                          checked={checked}
                          disabled={doc.status === "en_cours"}
                          onChange={() => toggleSource(doc.source)}
                        />
                        <span className={`assistant-file-ext ext-${ext.toLowerCase()}`}>
                          {ext}
                        </span>
                        <span className="assistant-source-info">
                          <strong title={doc.source}>{doc.source}</strong>
                          <small className={`assistant-doc-status is-${doc.status ?? "pret"}`}>
                            {doc.status === "en_cours" && t("assistant.statusProcessing")}
                            {doc.status === "erreur" && t("assistant.statusError")}
                            {(doc.status === "pret" || !doc.status) &&
                              t("assistant.statusReady", {
                                count: doc.chunks_count,
                              })}
                          </small>
                          {doc.status === "erreur" && doc.error && (
                            <em className="assistant-doc-error" title={doc.error}>
                              {doc.error}
                            </em>
                          )}
                        </span>
                      </label>
                      <button
                        type="button"
                        className="assistant-source-delete"
                        title={t("assistant.deleteSource")}
                        aria-label={t("assistant.deleteSource")}
                        onClick={() => void handleDeleteSource(doc.source)}
                      >
                        <svg
                          width="14"
                          height="14"
                          viewBox="0 0 24 24"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="2"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          aria-hidden="true"
                        >
                          <polyline points="3 6 5 6 21 6" />
                          <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
                          <path d="M10 11v6" />
                          <path d="M14 11v6" />
                        </svg>
                      </button>
                    </div>
                  );
                })
              )}
            </div>
            </>
          )
        ) : (
          <>
            {historySection}
            <div className="assistant-sidebar-note">
              <CadmIaLogo compact size={22} />
              <div>
                <strong>{t("assistant.safetyTips")}</strong>
                <p>{t("assistant.safetyTipsText")}</p>
              </div>
            </div>
          </>
        )}

        <div className="assistant-sidebar-bottom">
          <span className="assistant-status-dot" aria-hidden="true" /> {t("assistant.systemActive")}
        </div>
      </aside>

      <section className="assistant-main">
        <div className="assistant-topbar">
          <div className="assistant-mobile-brand">
            <CadmIaLogo size={32} /> CADM IA
          </div>
          <span className="assistant-topbar-title">{t("nav.assistant")}</span>
          <div className="assistant-topbar-actions">
            {messages.length > 0 && (
              <button type="button" className="assistant-mobile-new" onClick={startNewChat}>
                <span aria-hidden="true">＋</span> {t("assistant.new")}
              </button>
            )}
            <div className={`assistant-online${joignable ? "" : " is-offline"}`}>
              <span aria-hidden="true" /> {joignable ? t("assistant.online") : t("common.offline")}
            </div>
            {onClose && (
              <button
                type="button"
                className="assistant-close"
                onClick={onClose}
                aria-label={t("common.close")}
                title={t("common.close")}
              >
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  aria-hidden="true"
                >
                  <path d="M18 6 6 18M6 6l12 12" />
                </svg>
              </button>
            )}
          </div>
        </div>

        {/* Zone qui défile : accueil ou conversation */}
        <div className="assistant-scroll" ref={scrollRef}>
          {messages.length === 0 ? (
            <div className="assistant-welcome">
              <div className="assistant-orb" aria-hidden="true"><CadmIaLogo size={60} /></div>
              <div className="assistant-eyebrow">{t("assistant.preventEyebrow")}</div>
              <h1>{t("assistant.hello")}<br /><em>{t("assistant.help")}</em></h1>
              <p className="assistant-intro">{t("assistant.intro")}</p>
              <SuggestionsAssistant onPoser={(q) => void sendMessage(q)} />
            </div>
          ) : (
            <div className="assistant-chat" role="log" aria-live="polite" aria-label={t("assistant.conversationAria")}>
              <div className="assistant-chat-heading">
                <span className="assistant-mini-orb" aria-hidden="true"><CadmIaLogo compact size={36} /></span>
                <div>
                  <strong>{t("assistant.yourConversation")}</strong>
                  <small>{t("assistant.conversationSub")}</small>
                </div>
                <button
                  type="button"
                  className="assistant-export-btn"
                  onClick={exportConversation}
                  title={t("assistant.exportChat")}
                >
                  {t("assistant.exportChat")}
                </button>
              </div>
              {messages.map((message, index) => {
                const isLastAssistant =
                  message.role === "assistant" && index === messages.length - 1 && !loading;
                return (
                  <div className={`assistant-message-row ${message.role}`} key={`${index}-${message.role}`}>
                    {message.role === "assistant" && <span className="assistant-avatar" aria-hidden="true"><CadmIaLogo compact size={32} /></span>}
                    <div className={`assistant-message${message.stopped ? " is-stopped" : ""}`}>
                      <div className="assistant-message-head">
                        <span className="assistant-message-author">{message.role === "user" ? t("assistant.you") : t("assistant.bot")}</span>
                        {message.role === "assistant" && !message.stopped && !message.streaming && (
                          <div className="assistant-message-actions">
                            {isLastAssistant && (
                              <button
                                type="button"
                                className="assistant-copy-btn"
                                onClick={() => void regenerateLast()}
                                title={t("assistant.regenerate")}
                              >
                                ↻ {t("assistant.regenerate")}
                              </button>
                            )}
                            <button
                              type="button"
                              className={`assistant-copy-btn${copiedIndex === index ? " is-copied" : ""}`}
                              onClick={() => void copyMessage(index, sansNumerosInternes(message.text))}
                              title={t("assistant.copy")}
                            >
                              {copiedIndex === index ? `✓ ${t("assistant.copied")}` : t("assistant.copy")}
                            </button>
                          </div>
                        )}
                      </div>
                      {message.streaming && !message.text ? (
                        <div className="assistant-typing" role="status">
                          <span className="assistant-dots" aria-hidden="true"><i /><i /><i /></span>
                          {t("assistant.typing")}
                        </div>
                      ) : message.role === "assistant" && !message.streaming && !message.stopped ? (
                        <ContenuReponse
                          origine={message.origine}
                          complet={message.complet}
                          messageId={message.messageId}
                          choixFermes={index < messages.length - 1 || loading}
                          choixPris={message.choixPris}
                          onChoisir={(id, libelle) => void choisir(index, id, libelle)}
                          texte={<FormattedMessage text={message.text} />}
                        />
                      ) : (
                        <FormattedMessage text={message.text} />
                      )}
                      {message.role === "assistant" && !message.streaming && message.origine !== "base" && message.origine !== "conseil" && (
                        <ArticlesTrouves
                          articles={
                            message.articles && message.articles.length > 0
                              ? message.articles
                              : message.complet
                                ? articlesTrouves(
                                    message.complet.passages,
                                    messages[index - 1]?.role === "user" ? messages[index - 1].text : "",
                                    message.complet.reponse,
                                  )
                                : []
                          }
                        />
                      )}
                      {message.sources && message.sources.length > 0 && (
                        <div className="assistant-sources-chips">
                          <span className="assistant-sources-caption">{t("assistant.sources")}</span>
                          {message.sources.map((src) => (
                            <span key={src} className="assistant-source-chip" title={src}>
                              {src}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Saisie : toujours visible en bas, hors de la zone qui défile */}
        <div className="assistant-composer-area">
          <div className="assistant-composer-wrap">
            <form
              className="assistant-composer"
              onSubmit={(e) => {
                e.preventDefault();
                void sendMessage();
                textareaRef.current?.focus();
              }}
            >
              <textarea
                ref={textareaRef}
                value={question}
                dir={question.trim() ? detectTextDir(question) : "auto"}
                rows={1}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault();
                    void sendMessage();
                  }
                }}
                placeholder={t("assistant.placeholder")}
                aria-label={t("assistant.questionAria")}
              />
              <DicteeAssistant onTexte={(texte) => setQuestion(texte)} desactive={loading} />
              {loading ? (
                <button
                  type="button"
                  className="assistant-stop"
                  onClick={stopGeneration}
                  aria-label={t("assistant.stopAria")}
                  title={t("assistant.stopAria")}
                >
                  <span className="assistant-stop-icon" aria-hidden="true">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
                      <rect x="5" y="5" width="14" height="14" rx="2.5" />
                    </svg>
                  </span>
                  <span className="assistant-send-label">{t("assistant.stop")}</span>
                </button>
              ) : (
                <button
                  type="submit"
                  className="assistant-send"
                  disabled={!question.trim()}
                  aria-label={t("assistant.sendAria")}
                >
                  <span className="assistant-send-label">{t("assistant.send")}</span>
                  <span className="assistant-send-icon" aria-hidden="true">↑</span>
                </button>
              )}
            </form>
            <p className="assistant-disclaimer">
              {t("assistant.disclaimer")}
            </p>
          </div>
        </div>
      </section>
    </main>
  );
}