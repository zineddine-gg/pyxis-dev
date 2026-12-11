// Client API pour l'Assistant IA ORSEC (D8) et gestion des sources NotebookLM
import { API_URL } from "../config";
import { ApiError, request, tokenStore, upload } from "./http";

export type PassageRetrouve = {
  source: string;
  section?: string | null;
  texte: string;
  distance?: number | null;
};

export type ReponseAssistant = {
  reponse: string;
  sources: string[];
  passages: PassageRetrouve[];
  demande_par: string;
  role: string;
  conversation_id?: number | null;
};

export type ConversationSummary = {
  id: number;
  titre: string;
  cree_le: string;
  modifie_le: string;
  message_count: number;
};

export type ConversationMessage = {
  id: number;
  role: "user" | "assistant";
  contenu: string;
  sources: string[];
  cree_le: string;
};

export type ConversationDetail = {
  id: number;
  titre: string;
  cree_le: string;
  modifie_le: string;
  messages: ConversationMessage[];
};

export type AssistantDocument = {
  document_id?: number | null;
  source: string;
  chunks_count: number;
  origin: "system" | "upload" | string;
  status?: "en_cours" | "pret" | "erreur";
  error?: string | null;
  uploaded_by?: string | null;
  uploaded_by_role?: string | null;
  created_at?: string | null;
};

export type AssistantDocumentUpload = {
  document_id: number;
  source: string;
  status: "en_cours" | "pret" | "erreur";
  chunks_count: number;
  origin: string;
  uploaded_by?: string | null;
  uploaded_by_role?: string | null;
};

export type AssistantPreviewChunk = {
  chunk_index: number;
  section?: string | null;
  type: string;
  text: string;
};

export type AssistantDocumentStatus = {
  document_id: number;
  source: string;
  status: "en_cours" | "pret" | "erreur";
  error?: string | null;
  chunks_count: number;
  file_hash?: string | null;
  origin: string;
  uploaded_by?: string | null;
  uploaded_by_role?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  preview: AssistantPreviewChunk[];
};

export type HistoryMessage = {
  role: "user" | "assistant";
  content: string;
};

export async function askAssistant(
  question: string,
  k = 6,
  sources?: string[],
  history?: HistoryMessage[],
  signal?: AbortSignal,
  conversationId?: number | null
): Promise<ReponseAssistant> {
  const json: Record<string, unknown> = { question, k };
  if (sources !== undefined) json.sources = sources;
  if (history && history.length > 0) json.history = history;
  if (conversationId) json.conversation_id = conversationId;
  return request<ReponseAssistant>("/api/assistant/ask", {
    method: "POST",
    json,
    signal,
  });
}

export async function listAssistantConversations(): Promise<ConversationSummary[]> {
  return request<ConversationSummary[]>("/api/assistant/conversations");
}

export async function getAssistantConversation(conversationId: number): Promise<ConversationDetail> {
  return request<ConversationDetail>(`/api/assistant/conversations/${conversationId}`);
}

export async function renameAssistantConversation(
  conversationId: number,
  titre: string
): Promise<ConversationSummary> {
  return request<ConversationSummary>(`/api/assistant/conversations/${conversationId}`, {
    method: "PATCH",
    json: { titre },
  });
}

export async function askAssistantStream(
  params: {
    question: string;
    k?: number;
    sources?: string[];
    history?: HistoryMessage[];
    signal?: AbortSignal;
    conversationId?: number | null;
    onToken: (chunk: string) => void;
  }
): Promise<{ reponse: string; sources: string[]; conversation_id?: number | null }> {
  const { question, k = 6, sources, history, signal, conversationId, onToken } = params;
  const json: Record<string, unknown> = { question, k };
  if (sources !== undefined) json.sources = sources;
  if (history && history.length > 0) json.history = history;
  if (conversationId) json.conversation_id = conversationId;

  const headers: Record<string, string> = {
    Accept: "text/event-stream",
    "Content-Type": "application/json",
  };
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(`${API_URL}/api/assistant/ask/stream`, {
    method: "POST",
    headers,
    body: JSON.stringify(json),
    signal,
  });

  if (!response.ok || !response.body) {
    throw new ApiError(response.status, `Erreur ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalResult: { reponse: string; sources: string[]; conversation_id?: number | null } = {
    reponse: "",
    sources: [],
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";
    for (const part of parts) {
      const line = part
        .split("\n")
        .find((l) => l.startsWith("data:"));
      if (!line) continue;
      const raw = line.slice(5).trim();
      if (!raw) continue;
      const evt = JSON.parse(raw) as {
        type: string;
        text?: string;
        reponse?: string;
        sources?: string[];
        conversation_id?: number | null;
        detail?: string;
      };
      if (evt.type === "token" && evt.text) {
        onToken(evt.text);
      } else if (evt.type === "done") {
        finalResult = {
          reponse: evt.reponse ?? "",
          sources: evt.sources ?? [],
          conversation_id: evt.conversation_id ?? null,
        };
      } else if (evt.type === "error") {
        throw new ApiError(503, evt.detail || "Erreur IA");
      }
    }
  }

  return finalResult;
}

export async function deleteAssistantConversation(
  conversationId: number
): Promise<{ deleted: boolean; id: number }> {
  return request<{ deleted: boolean; id: number }>(`/api/assistant/conversations/${conversationId}`, {
    method: "DELETE",
  });
}

export async function listAssistantDocuments(): Promise<AssistantDocument[]> {
  return request<AssistantDocument[]>("/api/assistant/documents");
}

export async function uploadAssistantDocument(file: File): Promise<AssistantDocumentUpload> {
  const form = new FormData();
  form.append("file", file);
  return upload<AssistantDocumentUpload>("/api/assistant/documents", form);
}

export async function getAssistantDocumentStatus(
  documentId: number
): Promise<AssistantDocumentStatus> {
  return request<AssistantDocumentStatus>(`/api/assistant/documents/${documentId}/status`);
}

export async function deleteAssistantDocument(source: string): Promise<{ deleted_chunks: number; source: string }> {
  const encoded = encodeURIComponent(source);
  return request<{ deleted_chunks: number; source: string }>(`/api/assistant/documents/${encoded}`, {
    method: "DELETE",
  });
}
