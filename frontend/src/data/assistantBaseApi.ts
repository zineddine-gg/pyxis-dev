// Suite 6, tâche 39 : réponses tirées des données de l'application (tâche 38), à côté du client de l'équipe
// (assistantApi.ts reste tel quel). Même flux SSE ; l'événement de fin porte en plus les blocs typés.
import { API_URL } from "../config";
import { ApiError, request, tokenStore } from "./http";
import type { HistoryMessage, PassageRetrouve } from "./assistantApi";

export type ActionBase = { type: "appeler" | "ouvrir" | "carte"; libelle: string; valeur?: string; lien?: string };
export type ChoixBase = { id: string; libelle: string };
export type BlocBase =
  | { type: "texte"; texte: string }
  | { type: "choix"; question: string; choix: ChoixBase[]; texte: string }
  | { type: "lien"; libelle: string; lien: string; texte: string }
  | { type: "fiche"; titre: string; lignes: { libelle: string; valeur: string }[]; actions: ActionBase[]; texte: string }
  | {
      type: "tableau";
      titre: string;
      colonnes: string[];
      lignes: string[][];
      total: number;
      voir_tout: { libelle: string; lien: string } | null;
      texte: string;
    };

export type OrigineReponse = "documents" | "base" | "conseil";

export type ReponseComplete = {
  reponse: string;
  sources: string[];
  conversation_id?: number | null;
  origine: OrigineReponse;
  blocs: BlocBase[];
  source_donnees?: string | null;
  exercice: boolean;
  message_id?: number | null;
  langue?: "fr" | "ar" | null;
  /** Passages trouvés dans les documents : l'écran en tire les articles exacts. */
  passages: PassageRetrouve[];
};

/** Article d'un texte officiel (loi 24-04, décret 19-59, loi 25-11), mot pour mot. */
export type ArticleOfficiel = { reference: string; article: string; texte: string; complet: boolean; langue?: "fr" | "ar" };

/** Recherche sans IA dans les textes officiels : la réponse arrive avant celle du modèle. */
export function chercherTextesOfficiels(question: string): Promise<ArticleOfficiel[]> {
  return request<{ articles: ArticleOfficiel[] }>(
    `/api/assistant/textes-officiels?q=${encodeURIComponent(question.slice(0, 500))}`,
  ).then((r) => r.articles ?? []);
}

/** Source des réponses tirées des données (même texte que le serveur : SOURCE_BASE). */
export const SOURCE_BASE = "Données de l'application";

// Même motif que le serveur (assistant_ia/base/normalisation.py) : un numéro de 9 à 15 chiffres, espaces permis.
const TELEPHONE = /(?<!\d)(?:\+?\d[\s.-]?){8,14}\d(?!\d)/g;

/** Loi 25-11 : l'export d'une conversation ne garde aucun numéro de téléphone. */
export function masquerTelephones(texte: string, remplacement: string): string {
  return texte.replace(TELEPHONE, remplacement);
}

export function normaliserReponse(evt: Partial<ReponseComplete>): ReponseComplete {
  return {
    reponse: evt.reponse ?? "",
    sources: evt.sources ?? [],
    conversation_id: evt.conversation_id ?? null,
    origine: evt.origine ?? "documents",
    blocs: Array.isArray(evt.blocs) ? evt.blocs : [],
    source_donnees: evt.source_donnees ?? null,
    exercice: !!evt.exercice,
    message_id: evt.message_id ?? null,
    langue: evt.langue ?? null,
    passages: Array.isArray(evt.passages) ? evt.passages : [],
  };
}

export async function askAssistantStreamComplet(params: {
  question: string;
  k?: number;
  sources?: string[];
  history?: HistoryMessage[];
  signal?: AbortSignal;
  conversationId?: number | null;
  choix?: string | null;
  langue?: "fr" | "ar";
  onToken: (chunk: string) => void;
}): Promise<ReponseComplete> {
  const { question, k = 6, sources, history, signal, conversationId, choix, langue, onToken } = params;
  const json: Record<string, unknown> = { question, k };
  if (sources !== undefined) json.sources = sources;
  if (history && history.length > 0) json.history = history;
  if (conversationId) json.conversation_id = conversationId;
  if (choix) json.choix = choix;
  if (langue) json.langue = langue;
  const headers: Record<string, string> = { Accept: "text/event-stream", "Content-Type": "application/json" };
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(`${API_URL}/api/assistant/ask/stream`, {
    method: "POST",
    headers,
    body: JSON.stringify(json),
    signal,
  });
  if (!response.ok || !response.body) throw new ApiError(response.status, `Erreur ${response.status}`);
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let fin: ReponseComplete = normaliserReponse({});
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";
    for (const part of parts) {
      const line = part.split("\n").find((l) => l.startsWith("data:"));
      if (!line) continue;
      const raw = line.slice(5).trim();
      if (!raw) continue;
      const evt = JSON.parse(raw) as Partial<ReponseComplete> & { type: string; text?: string; detail?: string };
      if (evt.type === "token" && evt.text) onToken(evt.text);
      else if (evt.type === "done") fin = normaliserReponse(evt);
      else if (evt.type === "error") throw new ApiError(503, evt.detail || "Erreur IA");
    }
  }
  return fin;
}

/** « Afficher à nouveau » : le serveur relit les données avec les droits du moment (rien n'est enregistré). */
export function reafficherReponse(messageId: number, langue: "fr" | "ar"): Promise<ReponseComplete> {
  return request<Partial<ReponseComplete>>("/api/assistant/ask", {
    method: "POST",
    json: { question: "Afficher à nouveau", reafficher: messageId, langue },
  }).then(normaliserReponse);
}

export type SuggestionsAssistant = { questions: string[]; plan_en_cours: boolean; exercice: boolean };

export function suggestionsAssistant(langue: "fr" | "ar"): Promise<SuggestionsAssistant> {
  return request<SuggestionsAssistant>(`/api/assistant/base/suggestions?langue=${langue}`);
}
