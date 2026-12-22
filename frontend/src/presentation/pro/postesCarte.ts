// L4 (EQ02-453) : couleurs, légende et points des postes de commandement (tente du PCO, poste fixe du PCF) pour les
// cartes de la console de l'autorité et de la situation.

import { presents, type PosteCarte, type PosteCommandement } from "../../domain/postes";
import type { MapPoint } from "./ui";

export type Traduire = (key: string, params?: Record<string, string | number>) => string;

export const COULEUR_TENTE = "#c2410c";
export const COULEUR_FIXE = "#0f766e";
export const COULEUR_TRACE = "#94a3b8";
/** Postes d'un plan d'exercice : couleur à part, pour ne jamais les confondre avec ceux d'une vraie crise. */
export const COULEUR_EXERCICE = "#7c3aed";

/** Légende des postes (cartes de la console et de la situation). */
export const legendePostes = (t: Traduire, avecExercice = false) => [
  { color: COULEUR_TENTE, label: t("pc.legend.tente") },
  { color: COULEUR_FIXE, label: t("pc.legend.fixe") },
  ...(avecExercice ? [{ color: COULEUR_EXERCICE, label: t("pc.legend.exercice") }] : []),
];

export function point(
  p: PosteCommandement,
  t: Traduire,
  tc: (s: string) => string,
  prefixe = "",
  onClick?: () => void,
  exercice = false,
): MapPoint {
  const tente = p.nature === "tente";
  const ici = presents(p);
  const nom = tente ? t("pc.tente", { lieu: tc(p.territoire_nom) }) : t("pc.fixe");
  return {
    id: `${prefixe}poste-${p.id}`,
    pos: [p.latitude, p.longitude],
    color: exercice ? COULEUR_EXERCICE : tente ? COULEUR_TENTE : COULEUR_FIXE,
    size: 10,
    label: exercice ? t("pc.nomExercice", { nom }) : nom,
    sub: [
      t(`pc.e.${p.emplacement_code}`),
      tente ? `${t("pc.presents", { n: ici.length })} (${ici.map((x) => x.module_numero).join(", ")})` : null,
    ]
      .filter(Boolean)
      .join(" · "),
    // Suite 10, tâche 72 (revue IHM) : fiche en phrases courtes, sans la liste des numéros de modules.
    fiche: {
      faits: [t(`pc.e.${p.emplacement_code}`), ...(tente ? [t("pc.presents", { n: ici.length })] : [])],
      action: onClick ? t("sit.fiche.voirPlan") : undefined,
    },
    onClick,
  };
}

/** Points des postes ouverts pour la carte de la situation (tous les plans que le compte lit). */
export function pointsPostes(
  postes: PosteCarte[],
  t: Traduire,
  tc: (s: string) => string,
  onClick?: (planId: number) => void,
): MapPoint[] {
  return postes.map((c) =>
    point(c.poste, t, tc, `p${c.plan_id}-`, onClick ? () => onClick(c.plan_id) : undefined, c.exercice),
  );
}

