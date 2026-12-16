// Cas d'usage des signalements : création et suivi par le citoyen, alertes de module, confirmation ou rejet.

import { useEffect, useState } from "react";
import { signalementsApi } from "../data/signalementsApi";
import type { Gravite, NouveauSignalement, Signalement, Statut } from "../domain/signalement";
import { announce, useLiveAsync } from "./live";
import { useAsync } from "./useAsync";

export function useMesSignalements(statut?: Statut) {
  return useLiveAsync(() => signalementsApi.mine(statut), [statut]);
}

export function useSignalement(id: number) {
  return useLiveAsync(() => signalementsApi.get(id), [id]);
}

/** Alertes de son module sur son territoire (responsable PCO, directeur PCF). */
export function useAlertesModule(statut?: Statut) {
  return useLiveAsync(() => signalementsApi.alertesModule(statut), [statut]);
}

/** Type et gravité suggérés pour un signalement à vérifier (demandés une seule fois, rien n'est enregistré). */
export function useSuggestion(s: Signalement) {
  return useAsync(() => signalementsApi.suggerer(s), [s.id]);
}

/** URL locale de la photo (le fichier est protégé : il passe par l'API avec le jeton). */
export function usePhotoUrl(id: number, hasPhoto: boolean): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!hasPhoto) return;
    let objectUrl: string | null = null;
    let alive = true;
    signalementsApi
      .photo(id)
      .then((blob) => {
        if (!alive) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => alive && setUrl(null));
    return () => {
      alive = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      setUrl(null);
    };
  }, [id, hasPhoto]);
  return url;
}

export const signalementActions = {
  creer: (input: NouveauSignalement) => signalementsApi.create(input).then(announce),
  /** Vraie alerte : le type (corrigé ou non) décide des modules alertés (OC-11). */
  confirmer: (id: number, gravite: Gravite, motif?: string, categorie?: string) =>
    signalementsApi.confirm(id, gravite, motif, categorie).then(announce),
  rejeter: (id: number, motif: string) => signalementsApi.reject(id, motif).then(announce),
  /** Suite 7, tâche 49 : seul le clic du PCO change le type ; l'analyse de la photo ne corrige jamais seule. */
  corrigerType: (id: number, categorie: string, motif: string, precision: string) =>
    signalementsApi.corrigerType(id, categorie, motif, precision).then(announce),
  /** Aide à la décision : aucune donnée du signalement n'est modifiée par cet appel. */
  actionsIA: (id: number, categorie: string, gravite: Gravite) => signalementsApi.actionsIA(id, categorie, gravite),
};
