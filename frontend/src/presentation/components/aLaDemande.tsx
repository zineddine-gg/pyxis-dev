// Suite 11, tâche 89a : chargement plus léger (la fabrique est dans chargerALaDemande.ts). Les cartes (Leaflet et le
// fond de carte) ne font plus partie du premier chargement : chacune est chargée la première fois qu'un écran l'affiche. En attendant, un cadre de même hauteur dit
// « Chargement de la carte… » (pas de saut de la page quand la carte arrive).

import { Component, Suspense, type ReactNode } from "react";
import { useI18n } from "../../application/i18n";

export function CarteEnChargement({ hauteur }: { hauteur?: number | string }) {
  const { t } = useI18n();
  return (
    <div className="carte-chargement" style={{ minHeight: hauteur ?? 220 }} role="status" aria-busy="true">
      {t("s11.carte.chargement")}
    </div>
  );
}

/** Carte chargée : le cadre d'attente pendant le chargement, le message si le réseau manque. */
export function CarteChargee({ hauteur, children }: { hauteur?: number | string; children?: ReactNode }) {
  return (
    <SansReseau carte hauteur={hauteur}>
      <Suspense fallback={<CarteEnChargement hauteur={hauteur} />}>{children}</Suspense>
    </SansReseau>
  );
}

/** Page en cours de chargement (premier passage dans un espace). */
export function PageEnChargement() {
  const { t } = useI18n();
  return (
    <div className="page-chargement" role="status" aria-busy="true">
      {t("s11.page.chargement")}
    </div>
  );
}

function MessageSansReseau({ carte, hauteur, onReessayer }: { carte: boolean; hauteur?: number | string; onReessayer: () => void }) {
  const { t } = useI18n();
  return (
    <div className={carte ? "carte-chargement" : "page-chargement"} style={carte ? { minHeight: hauteur ?? 220 } : undefined} role="alert">
      <span>{t(carte ? "s11.carte.sansReseau" : "s11.page.sansReseau")}</span>{" "}
      <button type="button" className="chargement-reessayer" onClick={onReessayer}>
        {t("s11.reessayer")}
      </button>
    </div>
  );
}

/** Fichier pas encore gardé et réseau coupé : un message et « Réessayer », au lieu d'un écran blanc. */
export class SansReseau extends Component<{ children: ReactNode; carte?: boolean; hauteur?: number | string }, { echec: boolean }> {
  state = { echec: false };
  static getDerivedStateFromError() {
    return { echec: true };
  }
  render() {
    if (!this.state.echec) return this.props.children;
    // On recharge la page : le navigateur redemande le fichier (un fichier déjà refusé n'est pas redemandé sur place).
    const reessayer = () => window.location.reload();
    return <MessageSansReseau carte={!!this.props.carte} hauteur={this.props.hauteur} onReessayer={reessayer} />;
  }
}
