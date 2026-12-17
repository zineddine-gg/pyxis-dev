// Espace du plan (17/12) : plans actifs et demandes en attente, lus une seule fois pour tout l'espace pro (menu, bandeau,
// accueil), relus toutes les 10 s pendant un plan actif ou une demande en attente ; sinon (ou quand le flux en temps réel
// est ouvert, qui prévient déjà des changements) toutes les 30 s. Une notification nouvelle (plan déclenché, demande
// reçue) les relit aussitôt (useLiveAsync).
// Le bandeau « ◉ Plan <type> — <territoire> — <phase> [Entrer] » est sur chaque page de l'autorité (et de son
// représentant), du PCF et du PCO d'un module mobilisé ; l'accueil montre les mêmes lignes à la place du bandeau.

import { useCallback, useMemo, type ReactNode } from "react";
import { Link, useLocation } from "react-router";
import { useI18n } from "../../application/i18n";
import { nomType } from "../../application/libelles";
import { useFluxOuvert, useRafraichissement } from "../../application/live";
import { useDemandesEnAttenteSi, usePlansActifsSi } from "../../application/orsec";
import { can, type User } from "../../domain/auth";
import type { Plan } from "../../domain/orsec";
import { cheminEspace, modeEspace, plansDeLEspace } from "./espacePlan";
import { EspacePlanContexte, useEspacePlan, type EspacePlanValeur } from "./espacePlanEtat";
import { btn, useSpace } from "./space";
import { Badge } from "./ui";

export function EspacePlanProvider({ user, children }: { user: User; children: ReactNode }) {
  const admin = user.role_code === "admin";
  // Seuls les comptes qui ont un espace du plan (autorité ou son représentant, PCF, PCO) lisent les plans ici : l'agent,
  // le secrétaire général ou la cellule de veille n'interrogent rien toutes les 10 s.
  const litPlans = !admin && modeEspace(user) !== null && can(user, "plan:lire");
  const traiteDemandes = !admin && can(user, "demande:traiter");
  const plans = usePlansActifsSi(litPlans);
  const demandes = useDemandesEnAttenteSi(traiteDemandes);
  const flux = useFluxOuvert();
  const { reload: relirePlans } = plans;
  const { reload: relireDemandes } = demandes;
  const reload = useCallback(() => {
    relirePlans();
    relireDemandes();
  }, [relirePlans, relireDemandes]);
  const enCours = (plans.data?.length ?? 0) > 0 || (demandes.data?.length ?? 0) > 0;
  useRafraichissement(litPlans || traiteDemandes, reload, flux || !enCours ? 30_000 : 10_000);

  // Même contenu, même objet : le menu et le bandeau ne se redessinent que si un plan ou une demande change.
  const clePlans = JSON.stringify(plans.data ?? []);
  const nbDemandes = demandes.data?.length ?? 0;
  const charge = !litPlans || plans.data !== undefined;
  const valeur = useMemo<EspacePlanValeur>(() => {
    const liste = JSON.parse(clePlans) as Plan[];
    return { plans: liste, espace: plansDeLEspace(user, liste), demandesEnAttente: nbDemandes, charge, reload };
  }, [clePlans, nbDemandes, charge, reload, user]);
  return <EspacePlanContexte.Provider value={valeur}>{children}</EspacePlanContexte.Provider>;
}

/** « ◉ Plan <type> — <territoire> — <phase> », marque EXERCICE, gravité critique et bouton « Entrer ». */
export function LignePlan({ plan: p }: { plan: Plan }) {
  const { t, tc, lang } = useI18n();
  const space = useSpace();
  return (
    <div className={`ep-ligne${p.exercice ? " is-exercice" : ""}`}>
      <span className="ep-ligne__pastille" aria-hidden="true">
        ◉
      </span>
      <strong className="ep-ligne__texte">
        {t("ep.bandeau.plan", {
          type: nomType(t, lang, p.type.code, p.type.libelle),
          territoire: tc(p.territoire.nom),
          phase: t(`dom.phase.${p.phase}`),
        })}
      </strong>
      {p.exercice && <Badge tone="neutral">{t("ep.bandeau.exercice")}</Badge>}
      {p.gravite === "critique" && <Badge tone="danger">{t("grav.critique")}</Badge>}
      <Link to={cheminEspace(p.id)} className={btn(space, "primary", true)}>
        {t("ep.entrer")}
      </Link>
    </div>
  );
}

/** Bandeau des plans actifs, en haut de chaque page pro (sauf l'accueil, qui les montre lui-même, et le plan où l'on
 *  est déjà entré). */
export function BandeauPlansActifs() {
  const { pathname } = useLocation();
  const { espace } = useEspacePlan();
  const { t } = useI18n();
  if (pathname === "/pro" || pathname === "/pro/") return null;
  const courant = /^\/pro\/plan-actif\/(\d+)/.exec(pathname)?.[1];
  const lignes = espace.filter((p) => String(p.id) !== courant);
  if (!lignes.length) return null;
  return (
    <section className="ep-bandeau" aria-label={t("ep.bandeau.aria")}>
      {lignes.map((p) => (
        <LignePlan key={p.id} plan={p} />
      ))}
    </section>
  );
}
