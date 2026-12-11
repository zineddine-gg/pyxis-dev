// Petits compteurs réels sur le menu et les boutons de l'accueil (chargés seulement si le rôle y a accès).

import { useNonLusEchange } from "../../application/echanges";
import { useAppels, useDemandes, usePlansActifs, useRenfortsAValider, useRenfortsRecus, useTaches } from "../../application/orsec";
import { useAlertesModule } from "../../application/signalements";
import type { User } from "../../domain/auth";

function Count({ value, title }: { value: number | undefined; title: string }) {
  return value ? (
    <em className="pro-nav__count" title={title}>
      {value}
    </em>
  ) : null;
}

function PendingReports() {
  return <Count value={useAlertesModule("non_verifie").data?.length} title="Signalements à vérifier" />;
}
/** Module autre que la Protection civile : il ne vérifie rien, il répond aux demandes de renfort (OC-11). */
function PendingRenforts() {
  return <Count value={useRenfortsRecus().data?.filter((r) => r.etat === "envoyee").length} title="Renforts demandés" />;
}
/** L1 : PCF du module qui demande (la Protection civile) : renforts de son PCO à valider. */
function RenfortsAValider() {
  return <Count value={useRenfortsAValider().data?.length} title="Renforts à valider" />;
}
function PendingDemandes() {
  return <Count value={useDemandes("en_attente").data?.filter((d) => d.peut_traiter).length} title="Demandes à traiter" />;
}
function OpenTasks() {
  return <Count value={useTaches().data?.filter((t) => t.etat !== "termine").length} title="Tâches en cours" />;
}
function PendingCalls() {
  return <Count value={useAppels().data?.filter((a) => a.etat === "appele").length} title="Appels sans réponse" />;
}
function UnreadMessages() {
  return <Count value={useNonLusEchange().data?.non_lus} title="Messages non lus" />;
}
function ActivePlans() {
  return <Count value={usePlansActifs().data?.length} title="Plans actifs" />;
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
