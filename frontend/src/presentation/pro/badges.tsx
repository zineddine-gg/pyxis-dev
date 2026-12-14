// Petits compteurs réels sur le menu et les boutons de l'accueil (chargés seulement si le rôle y a accès).

import { useNonLusEchange } from "../../application/echanges";
import { useI18n } from "../../application/i18n";
import { useAppels, useDemandes, usePlansActifs, useRenfortsAValider, useRenfortsRecus, useTaches } from "../../application/orsec";
import { useAlertesModule } from "../../application/signalements";
import type { User } from "../../domain/auth";

/** `title` : clé i18n de l'infobulle. */
function Count({ value, title }: { value: number | undefined; title: string }) {
  const { t } = useI18n();
  return value ? (
    <em className="pro-nav__count" title={t(title)}>
      {value}
    </em>
  ) : null;
}

function PendingReports() {
  return <Count value={useAlertesModule("non_verifie").data?.length} title="bdg.signalements" />;
}
/** Module autre que la Protection civile : il ne vérifie rien, il répond aux demandes de renfort (OC-11). */
function PendingRenforts() {
  return <Count value={useRenfortsRecus().data?.filter((r) => r.etat === "envoyee").length} title="bdg.renforts" />;
}
/** L1 : PCF du module qui demande (la Protection civile) : renforts de son PCO à valider. */
function RenfortsAValider() {
  return <Count value={useRenfortsAValider().data?.length} title="bdg.renfortsAValider" />;
}
function PendingDemandes() {
  return <Count value={useDemandes("en_attente").data?.filter((d) => d.peut_traiter).length} title="bdg.demandes" />;
}
function OpenTasks() {
  return <Count value={useTaches().data?.filter((t) => t.etat !== "termine").length} title="bdg.taches" />;
}
function PendingCalls() {
  return <Count value={useAppels().data?.filter((a) => a.etat === "appele").length} title="bdg.appels" />;
}
function UnreadMessages() {
  return <Count value={useNonLusEchange().data?.non_lus} title="bdg.messages" />;
}
function ActivePlans() {
  return <Count value={usePlansActifs().data?.length} title="bdg.plans" />;
}

export function MenuBadge({ path, user }: { path: string; user: User }) {
  if (path === "alertes") return user.module_numero === 1 ? <PendingReports /> : <PendingRenforts />;
  if (path === "demandes") return <PendingDemandes />;
  if (path === "interventions" && user.role_code === "directeur_module" && user.module_numero === 1) return <RenfortsAValider />;
  if (path === "taches") return <OpenTasks />;
  if (path === "appels") return <PendingCalls />;
  if (path === "situation" && user.role_code !== "agent_module") return <ActivePlans />;
  if (path === "communication") return <UnreadMessages />;
  return null;
}
