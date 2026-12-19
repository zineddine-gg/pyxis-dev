// Suite 11, tâche 88 (P2 de la revue IHM) : un chiffre sur les onglets et les vues de l'espace du plan, avec un texte
// pour les lecteurs d'écran. Mêmes données que les compteurs du menu (badges.tsx, MenuBadge) : alertes à vérifier,
// renforts ou demandes à traiter, comptes rendus en retard, anomalies d'évacuation. Chaque compteur n'est chargé que
// pour une vue que le compte voit (ses droits restent contrôlés par le serveur ; un refus n'affiche rien).

import { useEffect, useState } from "react";
import { useDemandesPc } from "../../application/demandesPc";
import { useAnomaliesOuvertes } from "../../application/evacuations";
import { useI18n } from "../../application/i18n";
import { useRenfortsAValider, useRenfortsRecus } from "../../application/orsec";
import { useComptesRendusRetard } from "../../application/rappels";
import { useAlertesModule } from "../../application/signalements";
import type { User } from "../../domain/auth";
import type { Plan } from "../../domain/orsec";
import type { VueEspace } from "./espacePlan";

/** Chiffre visible et phrase lue par les lecteurs d'écran (« 3 alertes à vérifier »). */
export function Chiffre({ valeur, texte }: { valeur: number | undefined; texte: string }) {
  const { t } = useI18n();
  if (!valeur) return null;
  return (
    <em className="pro-nav__count" title={t(texte, { n: valeur })}>
      <span aria-hidden="true">{valeur}</span>
      <span className="ep-sr">{t(texte, { n: valeur })}</span>
    </em>
  );
}

type Rapport = (n: number | undefined) => void;

function AlertesAVerifier({ rapport }: { rapport: Rapport }) {
  const n = useAlertesModule("non_verifie").data?.length;
  useEffect(() => rapport(n), [n, rapport]);
  return null;
}
function RenfortsRecus({ rapport }: { rapport: Rapport }) {
  const n = useRenfortsRecus().data?.filter((r) => r.etat === "envoyee").length;
  useEffect(() => rapport(n), [n, rapport]);
  return null;
}
function RenfortsAValider({ rapport }: { rapport: Rapport }) {
  const n = useRenfortsAValider().data?.length;
  useEffect(() => rapport(n), [n, rapport]);
  return null;
}
function DemandesPcATraiter({ plan, rapport }: { plan: Plan; rapport: Rapport }) {
  const n = useDemandesPc(plan.id).data?.demandes.filter((d) => d.peut_transmettre || d.peut_refuser || d.peut_engager || d.peut_rendre_compte).length;
  useEffect(() => rapport(n), [n, rapport]);
  return null;
}
function ComptesRendusEnRetard({ plan, rapport }: { plan: Plan; rapport: Rapport }) {
  const n = useComptesRendusRetard(plan.id).data?.comptes_rendus.length;
  useEffect(() => rapport(n), [n, rapport]);
  return null;
}
function AnomaliesEvacuation({ plan, rapport }: { plan: Plan; rapport: Rapport }) {
  const n = useAnomaliesOuvertes(plan.id).data?.length;
  useEffect(() => rapport(n), [n, rapport]);
  return null;
}

/** Texte lu (clé i18n avec {n}) du compteur d'une vue ; null : la vue n'a pas de compteur. */
function texteDe(vue: VueEspace, user: User): string | null {
  switch (vue) {
    case "alertes":
      return user.module_numero === 1 ? "s11.bdg.alertes" : "s11.bdg.renforts";
    case "interventions":
      return user.role_code === "directeur_module" && user.module_numero === 1 ? "s11.bdg.renfortsAValider" : null;
    case "demandes-pc":
      return "s11.bdg.demandesPc";
    case "retards":
    case "comptes-rendus":
      return "s11.bdg.retards";
    case "evacuations":
      return "s11.bdg.anomalies";
    default:
      return null;
  }
}

/** Composant qui charge le compteur d'une vue et le rapporte. */
function Source({ vue, plan, user, rapport }: { vue: VueEspace; plan: Plan; user: User; rapport: Rapport }) {
  switch (vue) {
    case "alertes":
      return user.module_numero === 1 ? <AlertesAVerifier rapport={rapport} /> : <RenfortsRecus rapport={rapport} />;
    case "interventions":
      return <RenfortsAValider rapport={rapport} />;
    case "demandes-pc":
      return <DemandesPcATraiter plan={plan} rapport={rapport} />;
    case "retards":
    case "comptes-rendus":
      return <ComptesRendusEnRetard plan={plan} rapport={rapport} />;
    case "evacuations":
      return <AnomaliesEvacuation plan={plan} rapport={rapport} />;
    default:
      return null;
  }
}

/** Chiffre d'une vue (barre des vues de l'espace du plan). */
export function ChiffreVue({ vue, plan, user }: { vue: VueEspace; plan: Plan; user: User }) {
  const [n, setN] = useState<number | undefined>(undefined);
  const texte = texteDe(vue, user);
  if (!texte) return null;
  return (
    <>
      <Source vue={vue} plan={plan} user={user} rapport={setN} />
      <Chiffre valeur={n} texte={texte} />
    </>
  );
}

/** Chiffre d'un onglet : somme des chiffres de ses vues (une même source n'est comptée qu'une fois). */
export function ChiffreOnglet({ vues, plan, user }: { vues: VueEspace[]; plan: Plan; user: User }) {
  const [valeurs, setValeurs] = useState<Record<string, number | undefined>>({});
  const avecTexte = vues.filter((v) => texteDe(v, user));
  // « retards » et « comptes-rendus » lisent la même liste : une seule fois.
  const sources = avecTexte.filter((v) => !(v === "comptes-rendus" && avecTexte.includes("retards")));
  if (sources.length === 0) return null;
  const total = sources.reduce((somme, v) => somme + (valeurs[v] ?? 0), 0);
  return (
    <>
      {sources.map((v) => (
        <Source key={v} vue={v} plan={plan} user={user} rapport={(n) => setValeurs((avant) => (avant[v] === n ? avant : { ...avant, [v]: n }))} />
      ))}
      <Chiffre valeur={total} texte="s11.bdg.onglet" />
    </>
  );
}
