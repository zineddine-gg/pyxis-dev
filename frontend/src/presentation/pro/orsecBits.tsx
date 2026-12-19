// Éléments partagés par les écrans de la chaîne ORSEC : choix des agents, « hors de contrôle », badges.

import { Fragment, useState } from "react";
import { useI18n } from "../../application/i18n";
import { useNomModule } from "../../application/nomModule";
import { interventionActions } from "../../application/orsec";
import { tachesPour } from "../../domain/orsec";
import type { AgentModule, Effectifs, EtatIntervention, Intervention } from "../../domain/orsec";
import { lignePcf } from "./autorite";
import { AnnulationVolontaire } from "./annulation";
import { ReasonDialog } from "./dialogs";
import { Badge, type Tone } from "./ui";
import { useToast } from "./useToast";
import { useConfirmer } from "./useConfirmer";

const ETAT_TONE: Record<EtatIntervention, Tone> = {
  en_cours: "info",
  hors_controle: "danger",
  maitrisee: "success",
  terminee: "neutral",
};

export function EtatInterventionBadge({ etat }: { etat: EtatIntervention }) {
  const { t } = useI18n();
  return <Badge tone={ETAT_TONE[etat]}>{t(`dom.etatIntervention.${etat}`)}</Badge>;
}

/** Liste à cocher des agents du module ; seuls les agents disponibles peuvent être choisis (RG-O05).
 * `exercice` : nature de la mission visée ; pour une mission réelle, une tâche d'exercice ne grise pas l'agent. */
export function AgentPicker({
  agents,
  selected,
  onChange,
  exclude = [],
  exercice = true,
}: {
  agents: AgentModule[];
  selected: number[];
  onChange: (ids: number[]) => void;
  exclude?: number[];
  exercice?: boolean;
}) {
  const { t } = useI18n();
  const list = agents.filter((a) => !exclude.includes(a.id));
  if (list.length === 0) return <p className="pro-sub">{t("ob.aucunAgent")}</p>;
  return (
    <ul className="agent-picker">
      {list.map((a) => (
        <li key={a.id}>
          <label className={a.disponible && tachesPour(a, exercice) === 0 ? "" : "is-off"}>
            <input
              type="checkbox"
              disabled={!a.disponible || (tachesPour(a, exercice) > 0 && !selected.includes(a.id))}
              checked={selected.includes(a.id)}
              onChange={(e) => onChange(e.target.checked ? [...selected, a.id] : selected.filter((id) => id !== a.id))}
            />
            <span className="agent-picker__who">
              <strong>{a.nom_complet}</strong>
              <span>
                {t(!a.disponible ? "ob.indisponible" : tachesPour(a, exercice) > 0 ? "ob.occupe" : "ob.disponible")}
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
  const confirmer = useConfirmer();
  const { t } = useI18n();
  const { notify } = useToast();
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="rc-btn rc-btn--danger" onClick={() => setOpen(true)}>
        {t("ob.horsControle")}
      </button>
      {open && (
        <ReasonDialog
          title={t("ob.horsControleTitre", { ref: intervention.reference })}
          label={t("ob.horsControleQuestion")}
          phrases="horsControle"
          hint={t("ob.horsControleHint")}
          confirmLabel={t("ob.declarer")}
          danger
          onConfirm={async (motif) => {
            if (!(await confirmer(t("ob.confirmer", { ref: intervention.reference }), { danger: true }))) {
              throw new AnnulationVolontaire();
            }
            const { demande, pcf } = await interventionActions.horsControle(intervention.id, motif);
            notify(
              pcf.length
                ? t("ob.pcfPrevenu", { noms: pcf.join(", ") })
                : demande
                  ? t("ob.sansPcf", { ref: demande.reference, territoire: demande.territoire.nom })
                  : t("ob.dejaActif"),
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
  const { t } = useI18n();
  const { notify } = useToast();
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="rc-btn rc-btn--danger" onClick={() => setOpen(true)}>
        {t("ob.demanderMaire")}
      </button>
      {open && (
        <ReasonDialog
          title={t("ob.planOrsecCommune", { commune: intervention.signalement.commune })}
          label={t("ob.pourquoiPlan")}
          phrases="demandePlan"
          hint={t("ob.demandeHint")}
          confirmLabel={t("ob.envoyerApc")}
          danger
          onConfirm={async (motif) => {
            const { demande } = await interventionActions.demanderPlan(intervention.id, motif);
            notify(t("ob.demandeEnvoyee", { ref: demande.reference, territoire: demande.territoire.nom }));
          }}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}

/** Plan communal déjà déclenché : le PCF demande au président de l'APC de saisir le wali (plan de wilaya). */
export function DemanderEscaladeButton({ intervention }: { intervention: Intervention }) {
  const { t } = useI18n();
  const { notify } = useToast();
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="rc-btn rc-btn--danger" onClick={() => setOpen(true)}>
        {t("esc.bouton")}
      </button>
      {open && (
        <ReasonDialog
          title={t("esc.titre", { commune: intervention.signalement.commune })}
          label={t("esc.pourquoi")}
          phrases="niveauSuperieur"
          hint={t("esc.hint")}
          confirmLabel={t("ob.envoyerApc")}
          danger
          onConfirm={async (motif) => {
            await interventionActions.demanderEscalade(intervention.id, motif);
            notify(t("esc.envoyee"));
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
  const { t } = i18n;
  const nomModule = useNomModule();
  const [open, setOpen] = useState<number | null>(null);
  const basculer = (numero: number) => setOpen(open === numero ? null : numero);
  return (
    <div className="pro-table-wrap">
      <p className="pro-sub">
        {t("ob.totaux", { c: effectifs.total_confirmes, a: effectifs.total_appeles })}
      </p>
      <table className="pro-table is-clickable">
        <thead>
          <tr>
            <th>{t("ob.module")}</th>
            <th>{t("ob.confirmesAppeles")}</th>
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
                  <strong>{m.numero}.</strong> {nomModule(m.numero, m.nom)}
                  {!m.mobilise ? t("ob.libere") : m.etat === "attente" ? t("ob.attente") : ""}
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
                      {t("ob.indispoLiberes", { i: m.indisponibles, l: m.liberes })}
                    </p>
                    {m.agents.length === 0 ? (
                      <span className="pro-sub">{t("ob.aucunAppele")}</span>
                    ) : (
                      <ul className="pro-list">
                        {m.agents.map((a) => (
                          <li key={a.participation_id}>
                            {a.agent}
                            {a.commune && ` (${a.commune})`} — {t(`dom.etatParticipation.${a.etat}`)}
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
