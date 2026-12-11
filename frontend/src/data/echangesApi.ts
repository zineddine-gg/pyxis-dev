// Accès à l'API des échanges d'information (président de l'APC ou wali ↔ PCF du module 4 de son territoire, D16).

import type { ConversationEchange, MessageEchange } from "../domain/echanges";
import { request } from "./http";

const URL = "/api/echanges-information";

export const echangesApi = {
  /** Derniers messages ; `avant` : charger les messages plus anciens que celui-ci. */
  conversation: (limit = 50, avant?: number) =>
    request<ConversationEchange>(`${URL}?limit=${limit}${avant ? `&avant=${avant}` : ""}`),
  nonLus: () => request<{ non_lus: number }>(`${URL}/non-lus`),
  envoyer: (texte: string, planId: number | null) =>
    request<MessageEchange>(`${URL}/messages`, { method: "POST", json: { texte, plan_id: planId } }),
  marquerLus: () => request<{ non_lus: number }>(`${URL}/lu`, { method: "POST", json: {} }),
};
