// Cas d'usage des signalements : création et suivi par le citoyen, alertes de module, confirmation ou rejet.

import { useEffect, useState } from "react";
import { analysePhotoApi } from "../data/analysePhotoApi";
import { signalementsApi } from "../data/signalementsApi";
import type { AnalysePhoto } from "../domain/analysePhoto";
import type { Gravite, NatureRejet, NouveauSignalement, Signalement, Statut, Suggestion } from "../domain/signalement";
import { announce, useLiveAsync } from "./live";
import { useAsync } from "./useAsync";

export function useMesSignalements(statut?: Statut) {
  return useLiveAsync(() => signalementsApi.mine(statut), [statut]);
}

export function useSignalement(id: number) {
  return useLiveAsync(() => signalementsApi.get(id), [id]);
}

/** Tous les signalements réunis sur une alerte (relus dès que `version` change). */
export function useGroupe(id: number, version: string) {
  return useLiveAsync(() => signalementsApi.groupe(id), [id, version]);
}

/** Alertes de son module sur son territoire (responsable PCO, directeur PCF). */
export function useAlertesModule(statut?: Statut) {
  return useLiveAsync(() => signalementsApi.alertesModule(statut), [statut]);
}

/** Type et gravité suggérés pour un signalement à vérifier (demandés une seule fois, rien n'est enregistré). */
export function useSuggestion(s: Signalement) {
  // 19/12 : avec une photo, la description est facultative. Sans texte (moins de 5 caractères), la suggestion vient
  // de l'analyse de la photo par l'IA, si elle est terminée (sinon aucune suggestion, jamais d'appel en 422).
  return useAsync(
    () =>
      (s.description ?? "").trim().length >= 5
        ? signalementsApi.suggerer(s)
        : analysePhotoApi.lire(s.id).then((a) => suggestionDepuisPhoto(s, a)).catch(() => null),
    [s.id],
  );
}

/** Choix de l'application (19/12) : type = celui que la photo propose (sinon le type déclaré s'il concorde) ;
 * gravité = critique si des personnes sont en danger, grave si dégâts importants ou passage coupé, modérée si dégâts
 * légers ou passage gêné, sinon faible. Simple suggestion : rien n'est choisi d'office, le PCO décide. */
function suggestionDepuisPhoto(s: Signalement, a: AnalysePhoto | null): Suggestion | null {
  const r = a?.etat === "terminee" ? a.resultat : null;
  if (!r || r.hors_sujet || r.qualite === "inexploitable" || !r.elements.length) return null;
  const accord = a?.croisement?.type.accord === "accord";
  const categorie = a?.types_proposes?.[0] ?? (accord ? s.categorie : null);
  if (!categorie) return null;
  const gravite: Gravite =
    r.personnes_en_danger === "oui" ? 4
    : r.degats_visibles === "importants" || r.passage === "coupe" ? 3
    : r.degats_visibles === "legers" || r.passage === "gene" ? 2
    : 1;
  const forte = r.elements.some((e) => e.confiance === "forte");
  return { categorie, gravite, confiance: forte ? 0.8 : 0.6, explication: "photo" };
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
  /** Fausse alerte : erreur de bonne foi, ou volontaire (la seule qui compte contre son auteur). `version` : les
   * signalements lus par le PCO ; le serveur refuse le rejet si un autre est arrivé entre-temps. */
  rejeter: (id: number, motif: string, nature: NatureRejet | null, volontaires: number[] | undefined, version: string) =>
    signalementsApi.reject(id, motif, nature, volontaires, version).then(announce),
  /** Même catastrophe : la première alerte rejoint la seconde. */
  rattacher: (id: number, principalId: number) => signalementsApi.rattacher(id, principalId).then(announce),
  /** Autre catastrophe : le signalement reprend sa propre carte. */
  detacher: (id: number) => signalementsApi.detacher(id).then(announce),
  /** Suite 7, tâche 49 : seul le clic du PCO change le type ; l'analyse de la photo ne corrige jamais seule. */
  corrigerType: (id: number, categorie: string, motif: string, precision: string) =>
    signalementsApi.corrigerType(id, categorie, motif, precision).then(announce),
  /** Aide à la décision : aucune donnée du signalement n'est modifiée par cet appel. */
  actionsIA: (id: number, categorie: string, gravite: Gravite) => signalementsApi.actionsIA(id, categorie, gravite),
};
