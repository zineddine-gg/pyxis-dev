// 20/12 (décision de Zineddine du 19/12) : le P/APC (commune) et le wali (wilaya), ou leur représentant en cours,
// peuvent déclencher un plan ORSEC SEUL, sans demande du PCF. Le circuit par demande reste aussi.
// Le bouton ouvre la même fenêtre en 3 étapes que l'acceptation d'une demande :
//   ① Plan : type en pastilles (aucun pré-choisi ; types déjà actifs grisés), gravité (aucune pré-choisie), motif
//      obligatoire (pastilles et dictée) ;
//   ② Zone : pour C1, C2, C4, C5, C6, C9, zone proposée (IA ou règles) autour du centre du territoire, à corriger ;
//   ③ Prévenus : modules du type en lecture seule (jamais choisis), récapitulatif, un seul bouton.
// Toujours un plan RÉEL : un exercice se lance depuis « Exercices » (lot 1). Le serveur tranche tout (droits, 409 si un
// plan réel du même type est déjà actif, zone obligatoire) ; l'écran affiche sa réponse.

import { useState } from "react";
import { useNavigate } from "react-router";
import { useAuth } from "../../application/auth/useAuth";
import { useOptionsDeclenchement } from "../../application/evacuations";
import { useI18n } from "../../application/i18n";
import { libellePlan, nomType } from "../../application/libelles";
import { planActions, usePlansActifs, useReferentiel } from "../../application/orsec";
import { can, roleDeCrise, type User } from "../../domain/auth";
import { evacuationAuDeclenchement } from "../../domain/evacuation";
import { cheminEspace } from "./espacePlan";
import { FenetreDecision } from "./fenetreDecision";

const NIVEAU_DU_ROLE: Record<string, "commune" | "wilaya"> = { president_apc: "commune", wali: "wilaya" };

/** Le P/APC, le wali, ou leur représentant pendant une délégation en cours (le serveur tranche). */
function peutDeclencherSeul(user: User | null | undefined): user is User {
  return !!user && can(user, "plan:declencher") && roleDeCrise(user) in NIVEAU_DU_ROLE;
}

/** Bouton « Déclencher un plan » (accueil, onglet « Plans réels ») ; rien pour les autres comptes. */
export function BoutonDeclencherPlan() {
  const { user } = useAuth();
  const { t } = useI18n();
  const [ouverte, setOuverte] = useState(false);
  if (!peutDeclencherSeul(user)) return null;
  return (
    <>
      <div className="rc-actions dps-actions">
        <button type="button" className="rc-btn rc-btn--danger" onClick={() => setOuverte(true)}>
          {t("dps.bouton")}
        </button>
        <span className="pro-sub">{t("dps.boutonAide")}</span>
      </div>
      {ouverte && <FenetreDeclenchement user={user} onClose={() => setOuverte(false)} />}
    </>
  );
}

function FenetreDeclenchement({ user, onClose }: { user: User; onClose: () => void }) {
  const { t, lang } = useI18n();
  const navigate = useNavigate();
  const referentiel = useReferentiel();
  const actifs = usePlansActifs();
  const [type, setType] = useState("");
  const niveauCode = NIVEAU_DU_ROLE[roleDeCrise(user)];
  const avecEvacuation = evacuationAuDeclenchement(type);
  // Listes de l'étape ② et modules de l'étape ③ : demandées dès qu'un type est choisi (tous les types).
  const options = useOptionsDeclenchement(type, true);
  // Un seul plan réel par type et par territoire ; un exercice en cours ne bloque jamais le réel.
  const dejaActifs = new Set(
    (actifs.data ?? []).filter((p) => !p.exercice && p.territoire.id === user.territoire_id).map((p) => p.type.code),
  );
  const types = referentiel.data?.types ?? [];
  const choisi = types.find((ty) => ty.code === type);
  const territoire = user.territoire_nom ?? "";

  return (
    <FenetreDecision
      titre={t("dps.titre", { niveau: t(`dom.niveau.${niveauCode}`) })}
      onClose={onClose}
      avant={referentiel.error ? <p className="pro-banner tone-danger is-compact">{referentiel.error}</p> : undefined}
      listes={type ? (options.data ?? null) : null}
      listesErreur={type ? options.error : null}
      niveau={niveauCode}
      exercice={false}
      source={type && avecEvacuation ? { declenchement: type } : null}
      declenchement={{
        typeLibelle: choisi ? `${choisi.code} · ${nomType(t, lang, choisi.code, choisi.libelle)}` : "—",
        territoire: `${t(`dom.niveau.${niveauCode}`)} · ${territoire}`,
        motifDemande: "",
      }}
      choixType={{
        options: types.map((ty) => ({ code: ty.code, libelle: nomType(t, lang, ty.code, ty.libelle), dejaActif: dejaActifs.has(ty.code) })),
        value: type,
        onChange: setType,
      }}
      avecEvacuation={avecEvacuation}
      onEnvoyer={async ({ gravite, motif, evacuation }) => {
        const plan = await planActions.declencher(type, motif, false, gravite, evacuation);
        navigate(cheminEspace(plan.id));
        const message = t("s11.fd.okDeclenche", { p: libellePlan(t, lang, plan) });
        return evacuation ? `${message} ${t("s11.fd.okEvacuation")}` : message;
      }}
    />
  );
}
