// Petits éléments d'affichage partagés par les écrans de signalements (citoyen et modules).

import type { Statut } from "../../domain/signalement";
import { aLaDemande } from "./chargerALaDemande";
import "./SignalementBits.css";

export function StatutPill({ statut, label }: { statut: Statut; label: string }) {
  return (
    <span className={`statut-pill is-${statut}`}>
      <i aria-hidden="true" />
      {label}
    </span>
  );
}

/** Petite carte du lieu signalé, chargée à la demande. */
const MiniMapChargee = aLaDemande(() => import("./MiniMapLeaflet"), 220);
export function MiniMap(props: { lat: number; lng: number; height?: number }) {
  return <MiniMapChargee {...props} />;
}
