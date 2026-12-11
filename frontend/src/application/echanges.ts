// Cas d'usage des échanges d'information (président de l'APC ou wali ↔ PCF du module 4, D16) : le fil de la
// conversation du territoire et le compteur des messages non lus (rechargés à l'arrivée d'une notification, comme
// les autres écrans).

import { echangesApi } from "../data/echangesApi";
import { announce, useLiveAsync } from "./live";

export const useConversationEchange = () => useLiveAsync(() => echangesApi.conversation(), []);
export const useNonLusEchange = () => useLiveAsync(() => echangesApi.nonLus(), []);

export const echangeActions = {
  envoyer: (texte: string, planId: number | null) => echangesApi.envoyer(texte, planId).then(announce),
  marquerLus: () => echangesApi.marquerLus().then(announce),
  plusAnciens: (avant: number) => echangesApi.conversation(50, avant),
};
