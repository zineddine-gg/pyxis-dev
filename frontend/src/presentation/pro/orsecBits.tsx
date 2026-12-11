// Éléments partagés par les écrans de la chaîne ORSEC : choix des agents, « hors de contrôle », badges.

import { Fragment, useState } from "react";
import { useI18n } from "../../application/i18n";
import { interventionActions } from "../../application/orsec";
import type { AgentModule, Effectifs, EtatIntervention, Intervention } from "../../domain/orsec";
import { ETATS_INTERVENTION, ETATS_PARTICIPATION } from "../../domain/orsec";
import { lignePcf } from "./autorite";
import { ReasonDialog } from "./dialogs";
import { Badge, type Tone } from "./ui";
import { useToast } from "./useToast";

const ETAT_TONE: Record<EtatIntervention, Tone> = {
  en_cours: "info",
  hors_controle: "danger",
  maitrisee: "success",
  terminee: "neutral",
};

export function EtatInterventionBadge({ etat }: { etat: EtatIntervention }) {
  return <Badge tone={ETAT_TONE[etat]}>{ETATS_INTERVENTION[etat]}</Badge>;
}

/** Liste à cocher des agents du module ; seuls les agents disponibles peuvent être choisis (RG-O05). */
export function AgentPicker({
  agents,
  selected,
  onChange,
  exclude = [],
}: {
  agents: AgentModule[];
  selected: number[];
  onChange: (ids: number[]) => void;
  exclude?: number[];
}) {
  const list = agents.filter((a) => !exclude.includes(a.id));
  if (list.length === 0) return <p className="pro-sub">Aucun agent de votre module dans cette commune.</p>;
  return (
    <ul className="agent-picker">
      {list.map((a) => (
        <li key={a.id}>
          <label className={a.disponible && a.taches_en_cours === 0 ? "" : "is-off"}>
            <input
              type="checkbox"
              disabled={!a.disponible || (a.taches_en_cours > 0 && !selected.includes(a.id))}
              checked={selected.includes(a.id)}
              onChange={(e) => onChange(e.target.checked ? [...selected, a.id] : selected.filter((id) => id !== a.id))}
            />
            <span className="agent-picker__who">
              <strong>{a.nom_complet}</strong>
              <span>
                {!a.disponible ? "Indisponible" : a.taches_en_cours > 0 ? "Occupé : déjà en mission (une à la fois)" : "Disponible"}
              </span>
            </span>
          </label>
        </li>
      ))}
    </ul>
  );
}

/** PCO, bouton rouge : motif obligatoire, puis confirmation. Le PCF est prévenu et saisira le président de l'APC. */
export function HorsControleButton({ intervention, onDone }: { intervention: Intervention; onDone?: () => void }) {
  const { notify } = useToast();
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="rc-btn rc-btn--danger" onClick={() => setOpen(true)}>
        Hors de contrôle
      </button>
      {open && (
        <ReasonDialog
          title={`Hors de contrôle — ${intervention.reference}`}
          label="Pourquoi la situation échappe-t-elle à votre module ?"
          phrases="horsControle"
          hint="Obligatoire. Le PCF (directeur du module) est prévenu aussitôt par une alerte sonore : c'est lui qui demande au président de l'APC de déclencher le plan ORSEC."
          confirmLabel="Déclarer hors de contrôle"
          danger
          onConfirm={async (motif) => {
            if (!window.confirm(`Confirmer : ${intervention.reference} est hors de contrôle ? Le PCF sera prévenu.`)) {
              throw new Error("Déclaration annulée.");
            }
            const { demande, pcf } = await interventionActions.horsControle(intervention.id, motif);
            notify(
              pcf.length
                ? `PCF prévenu : ${pcf.join(", ")}. Il saisira le président de l'APC.`
                : demande
                  ? `Aucun PCF sur ce territoire : demande ${demande.reference} envoyée directement au président de l'APC de ${demande.territoire.nom}.`
                  : "Situation déclarée hors de contrôle (un plan communal est déjà actif).",
            );
            onDone?.();
          }}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}

/** PCF : demande au président de l'APC de déclencher le plan ORSEC communal (motif obligatoire). */
export function DemanderPlanButton({ intervention }: { intervention: Intervention }) {
  const { notify } = useToast();
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="rc-btn rc-btn--danger" onClick={() => setOpen(true)}>
        Demander le plan ORSEC au maire
      </button>
      {open && (
        <ReasonDialog
          title={`Plan ORSEC — ${intervention.signalement.commune}`}
          label="Pourquoi faut-il déclencher le plan communal ?"
          phrases="demandePlan"
          hint="Obligatoire. Le président de l'APC reçoit la demande avec une alerte sonore et décide du déclenchement."
          confirmLabel="Envoyer la demande au président de l'APC"
          danger
          onConfirm={async (motif) => {
            const { demande } = await interventionActions.demanderPlan(intervention.id, motif);
            notify(`Demande ${demande.reference} envoyée au président de l'APC de ${demande.territoire.nom}.`);
          }}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}

/** Effectifs d'un plan par module (RG-O11). À l'arrivée : « confirmés / appelés » par module ; un clic sur la
 *  ligne déplie les indisponibles, les libérés et la liste des agents. */
export function EffectifsTable({ effectifs }: { effectifs: Effectifs }) {
  const i18n = useI18n();
  const [open, setOpen] = useState<number | null>(null);
  const basculer = (numero: number) => setOpen(open === numero ? null : numero);
  return (
    <div className="pro-table-wrap">
      <p className="pro-sub">
        {effectifs.total_confirmes} confirmé(s) sur {effectifs.total_appeles} appelé(s)
      </p>
      <table className="pro-table is-clickable">
        <thead>
          <tr>
            <th>Module</th>
            <th>Confirmés / appelés</th>
          </tr>
        </thead>
        <tbody>
          {effectifs.modules.map((m) => (
            <Fragment key={m.numero}>
              <tr
                className={m.mobilise ? "" : "is-disabled"}
                tabIndex={0}
                aria-expanded={open === m.numero}
                onClick={() => basculer(m.numero)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    basculer(m.numero);
                  }
                }}
              >
                <td>
                  <span className={`pro-row-chevron${open === m.numero ? " is-open" : ""}`} aria-hidden="true">
                    ›
                  </span>
                  <strong>{m.numero}.</strong> {m.nom}
                  {!m.mobilise ? " (libéré)" : m.etat === "attente" ? " (en attente)" : ""}
                </td>
                <td>
                  {m.confirmes} / {m.appeles}
                </td>
              </tr>
              {open === m.numero && (
                <tr>
                  <td colSpan={2}>
                    <p className="pro-sub">
                      {m.autorite && <>{lignePcf(i18n, m.autorite, m.numero)} · </>}
                      Indisponibles : {m.indisponibles} · Libérés : {m.liberes}
                    </p>
                    {m.agents.length === 0 ? (
                      <span className="pro-sub">Aucun agent appelé pour ce module (aucun agent disponible sur le territoire, ou déjà engagé sur un autre plan).</span>
                    ) : (
                      <ul className="pro-list">
                        {m.agents.map((a) => (
                          <li key={a.participation_id}>
                            {a.agent}
                            {a.commune && ` (${a.commune})`} — {ETATS_PARTICIPATION[a.etat]}
                          </li>
                        ))}
                      </ul>
                    )}
                  </td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}
