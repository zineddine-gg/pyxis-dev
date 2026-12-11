// Accès à la traduction locale (français, arabe, kabyle, anglais) : le texte est traduit sur le serveur, sans Internet.

import { request } from "./http";

export type LangueTraduction = "fr" | "ar" | "kab" | "en";

export type EtatTraduction = {
  disponible: boolean;
  message: string;
  langues: LangueTraduction[];
  taille_max: number;
};

export type Traduction = { texte: string; source: LangueTraduction; cible: LangueTraduction };

export const traductionApi = {
  etat: () => request<EtatTraduction>("/api/traduction/etat"),
  traduire: (texte: string, cible: LangueTraduction, source: LangueTraduction | "auto" = "auto") =>
    request<Traduction>("/api/traduction", { method: "POST", json: { texte, source, cible } }),
};
