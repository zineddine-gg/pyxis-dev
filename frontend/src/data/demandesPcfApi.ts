// Accès à l'API du lot L4, tâche A : renforts décidés par le PCF du module demandé, demandes internes du PCO à son PCF,
// ressources du PCF (agents par leur nom, inventaire), messages entre PCF d'un plan.

import type {
  DemandeInterne,
  DemandeInterneIn,
  DemandeInterneRecue,
  DecisionPcf,
  FilPcf,
  MotifDecisionPcf,
  MessagePcf,
  MotifRefusPcf,
  MoyenChoisi,
  OptionsDemandeInterne,
  PhraseMessagePcf,
  RegistreDecisionsPcf,
  RessourcesPcf,
} from "../domain/demandesPcf";
import type { RenfortRecu } from "../domain/orsec";
import { request } from "./http";

const post = <T>(path: string, json: unknown) => request<T>(path, { method: "POST", json });

export const demandesPcfApi = {
  ressources: () => request<RessourcesPcf>("/api/demandes-pcf/ressources"),
  // Renforts transmis au module de ce PCF (circuit « pcf »).
  renfortsADecider: () => request<RenfortRecu[]>("/api/demandes-renfort/a-decider"),
  envoyerRenfort: (id: number, agents: number[], moyens: MoyenChoisi[]) =>
    post<RenfortRecu>(`/api/demandes-renfort/${id}/envoyer`, { agents, moyens }),
  refuserRenfort: (id: number, motif_code: MotifRefusPcf, precision: string) =>
    post<RenfortRecu>(`/api/demandes-renfort/${id}/refus-pcf`, { motif_code, precision }),
  // Demandes internes du PCO à son PCF.
  optionsInterne: (interventionId: number) =>
    request<OptionsDemandeInterne>(`/api/interventions/${interventionId}/demandes-internes/options`),
  demander: (interventionId: number, data: DemandeInterneIn) =>
    post<DemandeInterne>(`/api/interventions/${interventionId}/demandes-internes`, data),
  aTraiter: () => request<DemandeInterneRecue[]>("/api/demandes-internes/a-traiter"),
  envoyerInterne: (id: number, agents: number[], moyens: MoyenChoisi[]) =>
    post<DemandeInterneRecue>(`/api/demandes-internes/${id}/envoyer`, { agents, moyens }),
  refuserInterne: (id: number, motif_code: MotifRefusPcf, precision: string) =>
    post<DemandeInterneRecue>(`/api/demandes-internes/${id}/refuser`, { motif_code, precision }),
  // Messages entre PCF d'un plan.
  fil: (planId: number) => request<FilPcf>(`/api/plans/${planId}/messages-pcf`),
  ecrire: (planId: number, phrase_code: PhraseMessagePcf, precision: string) =>
    post<MessagePcf>(`/api/plans/${planId}/messages-pcf`, { phrase_code, precision }),
  // Suite, tâche 8 : registre des décisions des PCF d'un plan.
  decisions: (planId: number) => request<RegistreDecisionsPcf>(`/api/plans/${planId}/decisions-pcf`),
  decider: (planId: number, motif_code: MotifDecisionPcf, precision: string, modules: number[]) =>
    post<DecisionPcf>(`/api/plans/${planId}/decisions-pcf`, { motif_code, precision, modules }),
};
