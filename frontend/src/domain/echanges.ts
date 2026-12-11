// Information de la population (D16) : échanges entre le président de l'APC (commune) ou le wali (wilaya) et le PCF du
// module 4 « Communication et information » de son territoire (miroir de backend/app/modules/echanges_information).

/** Côté de la conversation : président de l'APC, wali ou PCF du module 4 ; « sg » : ancien message du secrétaire
 *  général (avant le sprint 6), seulement lu. */
export type CoteEchange = "apc" | "wali" | "pcf" | "sg";

export type ParticipantEchange = {
  id: number;
  nom: string;
  role: string;
  /** Titre officiel (« Président de l'APC de … », « Cabinet du président de l'APC ») ; vide : le nom. */
  titre: string | null;
};

export type PlanActifEchange = {
  id: number;
  reference: string;
  libelle: string;
  type_libelle: string;
  exercice: boolean;
};

export type MessageEchange = {
  id: number;
  cote: CoteEchange;
  de_moi: boolean;
  auteur: ParticipantEchange;
  texte: string;
  plan_id: number | null;
  plan_reference: string | null;
  cree_le: string;
  lu_le: string | null;
};

export type ConversationEchange = {
  territoire_id: number;
  territoire: string;
  /** Nom seul (« El Kseur ») : l'écran compose « la commune de … » dans la langue choisie. */
  territoire_nom: string;
  territoire_type: "commune" | "wilaya";
  cote: CoteEchange;
  interlocuteurs: ParticipantEchange[];
  peut_ecrire: boolean;
  plans_actifs: PlanActifEchange[];
  /** Du plus ancien au plus récent. */
  messages: MessageEchange[];
  /** Il reste des messages plus anciens à charger. */
  a_plus: boolean;
  non_lus: number;
  texte_max: number;
};

/** Seuls le président de l'APC ou le wali et le PCF du module 4 de son territoire prennent part aux échanges. */
export const MODULE_COMMUNICATION = 4;

/** Côté de l'autorité selon le niveau du territoire : président de l'APC pour une commune, wali pour une wilaya. */
export function coteAutorite(niveau: "commune" | "wilaya"): CoteEchange {
  return niveau === "wilaya" ? "wali" : "apc";
}
