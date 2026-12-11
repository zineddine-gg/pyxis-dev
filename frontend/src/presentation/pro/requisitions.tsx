// L4 (EQ02-454, tâche C) : registre des réquisitions d'un plan déclenché (décret 19-59, art. 42 ; loi 24-04, art. 70),
// dans la console de l'autorité. Tenu par l'autorité du plan (P/APC ou wali, ou son représentant) ; lu aussi par les PCF
// des modules mobilisés. Catégorie, motif et état au retour sont choisis dans des listes (choix de l'application) ;
// la précision se dicte. Le serveur reste juge des droits, des dates et des saisies.

import { useState, type FormEvent } from "react";
import { useI18n } from "../../application/i18n";
import { useRafraichissement } from "../../application/live";
import { requisitionActions, useRegistreRequisitions } from "../../application/requisitions";
import { errorMessage } from "../../application/useAsync";
import type { Plan } from "../../domain/orsec";
import {
  ARRETE_REQ_MAX,
  DESIGNATION_REQ_MAX,
  ETATS_A_PRECISER,
  MOTIFS_REQUISITION,
  PRECISION_REQ_MAX,
  PRECISION_REQ_MIN,
  PROPRIETAIRE_REQ_MAX,
  QUANTITE_REQ_MAX,
  categoriesDe,
  erreurRequisition,
  erreurRestitution,
  etatsRetourDe,
  heureAlgerie,
  type NatureRequisition,
  type Requisition,
  type RequisitionSaisie,
} from "../../domain/requisitions";
import { formatDateTime } from "../format";
import PhrasesRapides from "../components/PhrasesRapides";
import TexteDictable from "../components/TexteDictable";
import { useToast } from "./useToast";
import { Badge, Chips, Drawer, Empty, Field } from "./ui";

const vide = (): RequisitionSaisie => ({
  nature: "moyen",
  categorie: "",
  designation: "",
  quantite: 1,
  proprietaire: "",
  motif_code: "",
  motif_precision: "",
  reference_arrete: "",
  debut: heureAlgerie(),
  fin_prevue: heureAlgerie(24),
});

/** Registre des réquisitions d'un plan : liste, enregistrement et restitution selon les droits donnés par le serveur. */
export function RegistreRequisitions({ plan }: { plan: Plan }) {
  const { t } = useI18n();
  const registre = useRegistreRequisitions(plan.id);
  useRafraichissement(plan.etat === "declenche", registre.reload);
  const [ajout, setAjout] = useState(false);
  const [restitution, setRestitution] = useState<Requisition | null>(null);
  const d = registre.data;
  if (registre.error) return null; // Compte sans droit de lecture : rien à montrer.
  const aRestituer = d?.requisitions.filter((r) => !r.restituee).length ?? 0;
  return (
    <details className="pro-plus">
      <summary>{t("req.summary", { n: d?.requisitions.length ?? 0, r: aRestituer })}</summary>
      <p className="pro-sub">{t("req.lead")}</p>
      {d && !d.peut_gerer && <p className="pro-sub">{t("req.readOnly")}</p>}
      {d && d.peut_gerer && d.actif && !ajout && (
        <button type="button" className="ad-btn ad-btn--primary" onClick={() => setAjout(true)}>
          {t("req.add")}
        </button>
      )}
      {d && d.peut_gerer && d.actif && ajout && <FormulaireRequisition planId={plan.id} onClose={() => setAjout(false)} />}
      {d && d.requisitions.length === 0 && <Empty>{t("req.none")}</Empty>}
      {d && d.requisitions.length > 0 && (
        <TableRequisitions lignes={d.requisitions} peutRestituer={d.peut_gerer} onRestituer={setRestitution} />
      )}
      {restitution && <DialogueRestitution requisition={restitution} onClose={() => setRestitution(null)} />}
    </details>
  );
}

function quoi(t: (k: string, v?: Record<string, string | number>) => string, r: Requisition): string {
  return `${r.quantite} × ${t(`req.cat.${r.nature}.${r.categorie}`)} : ${r.designation}`;
}

function TableRequisitions({ lignes, peutRestituer, onRestituer }: {
  lignes: Requisition[];
  peutRestituer: boolean;
  onRestituer: (r: Requisition) => void;
}) {
  const { t, lang } = useI18n();
  return (
    <div className="ad-table-wrap">
      <table className="ad-table">
        <thead>
          <tr>
            <th>{t("req.col.quoi")}</th>
            <th>{t("req.col.proprietaire")}</th>
            <th>{t("req.col.arrete")}</th>
            <th>{t("req.col.periode")}</th>
            <th>{t("req.col.retour")}</th>
          </tr>
        </thead>
        <tbody>
          {lignes.map((r) => (
            <tr key={r.id}>
              <td>
                <strong>{quoi(t, r)}</strong>
                <br />
                <small>
                  {t(`req.m.${r.motif_code}`)}
                  {r.motif_precision && ` — ${r.motif_precision}`}
                </small>
                <br />
                <small>
                  {t("req.by", { qui: r.cree_par })}
                  {r.au_nom_de && ` ${t("req.onBehalf", { qui: r.au_nom_de })}`}
                </small>
                {r.exercice && <> <Badge tone="info">{t("req.exercise")}</Badge></>}
              </td>
              <td>{r.proprietaire}</td>
              <td>{r.reference_arrete}</td>
              <td>{t("req.periode", { debut: formatDateTime(r.debut, lang), fin: formatDateTime(r.fin_prevue, lang) })}</td>
              <td>
                {r.restituee && r.restitue_le ? (
                  <>
                    <Badge tone="success">
                      {t("req.returned", {
                        date: formatDateTime(r.restitue_le, lang),
                        etat: r.etat_retour_code ? t(`req.e.${r.etat_retour_code}`) : "",
                      })}
                    </Badge>
                    {r.etat_retour_precision && (
                      <>
                        <br />
                        <small>{r.etat_retour_precision}</small>
                      </>
                    )}
                  </>
                ) : (
                  <>
                    <Badge tone={r.depassee ? "danger" : "warning"}>{t(r.depassee ? "req.overdue" : "req.notReturned")}</Badge>
                    {peutRestituer && (
                      <>
                        {" "}
                        <button type="button" className="ad-btn ad-btn--soft ad-btn--small" onClick={() => onRestituer(r)}>
                          {t("req.restituer")}
                        </button>
                      </>
                    )}
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function FormulaireRequisition({ planId, onClose }: { planId: number; onClose: () => void }) {
  const { t } = useI18n();
  const { notify } = useToast();
  const [s, setS] = useState<RequisitionSaisie>(vide);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const maj = (changes: Partial<RequisitionSaisie>) => setS({ ...s, ...changes });

  async function envoyer(e: FormEvent) {
    e.preventDefault();
    const code = erreurRequisition(s);
    if (code) {
      setErreur(t(`req.err.${code}`, { min: PRECISION_REQ_MIN }));
      return;
    }
    setErreur(null);
    setPending(true);
    try {
      await requisitionActions.enregistrer(planId, {
        ...s,
        designation: s.designation.trim(),
        proprietaire: s.proprietaire.trim(),
        reference_arrete: s.reference_arrete.trim(),
        motif_precision: s.motif_precision.trim(),
      });
      notify(t("req.saved"));
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form" onSubmit={envoyer} aria-label={t("req.add")}>
      <Field label={t("req.nature")} wide>
        <Chips<NatureRequisition>
          label={t("req.nature")}
          value={s.nature}
          onChange={(nature) => maj({ nature, categorie: "" })}
          options={(["moyen", "personne"] as const).map((n) => ({ value: n, label: t(`req.nature.${n}`) }))}
        />
      </Field>
      <Field label={t("req.categorie")} wide>
        <Chips<string>
          label={t("req.categorie")}
          value={s.categorie}
          onChange={(categorie) => maj({ categorie })}
          options={categoriesDe(s.nature).map((c) => ({ value: c, label: t(`req.cat.${s.nature}.${c}`) }))}
        />
      </Field>
      <Field label={t("req.designation")} wide>
        <input className="pro-input" required minLength={2} maxLength={DESIGNATION_REQ_MAX} value={s.designation}
          onChange={(e) => maj({ designation: e.target.value })} />
      </Field>
      <Field label={t("req.quantite")}>
        <input className="pro-input" type="number" min={1} max={QUANTITE_REQ_MAX} required value={s.quantite}
          onChange={(e) => maj({ quantite: Number(e.target.value) || 1 })} />
      </Field>
      <Field label={t("req.proprietaire")} wide>
        <input className="pro-input" required minLength={2} maxLength={PROPRIETAIRE_REQ_MAX} value={s.proprietaire}
          onChange={(e) => maj({ proprietaire: e.target.value })} />
      </Field>
      <Field label={t("req.motif")} wide>
        <Chips<string>
          label={t("req.motif")}
          value={s.motif_code}
          onChange={(motif_code) => maj({ motif_code })}
          options={MOTIFS_REQUISITION.map((m) => ({ value: m, label: t(`req.m.${m}`) }))}
        />
      </Field>
      <Field label={t(s.motif_code === "autre" ? "req.precisionAutre" : "req.precision")} wide>
        <PhrasesRapides groupe="requisition" value={s.motif_precision} maxLength={PRECISION_REQ_MAX}
          onChange={(motif_precision) => maj({ motif_precision })} />
        <TexteDictable rows={2} maxLength={PRECISION_REQ_MAX} value={s.motif_precision}
          onChange={(motif_precision) => maj({ motif_precision })} />
      </Field>
      <Field label={t("req.arrete")}>
        <input className="pro-input" required minLength={2} maxLength={ARRETE_REQ_MAX} value={s.reference_arrete}
          onChange={(e) => maj({ reference_arrete: e.target.value })} />
      </Field>
      <Field label={t("req.debut")}>
        <input className="pro-input" type="datetime-local" required value={s.debut}
          onChange={(e) => maj({ debut: e.target.value })} />
      </Field>
      <Field label={t("req.fin")}>
        <input className="pro-input" type="datetime-local" required value={s.fin_prevue}
          onChange={(e) => maj({ fin_prevue: e.target.value })} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="button" className="ad-btn ad-btn--soft" onClick={onClose}>×</button>
        <button type="submit" className="ad-btn ad-btn--primary" disabled={pending}>
          {t(pending ? "req.sending" : "req.save")}
        </button>
      </div>
    </form>
  );
}

function DialogueRestitution({ requisition: r, onClose }: { requisition: Requisition; onClose: () => void }) {
  const { t } = useI18n();
  const { notify } = useToast();
  const [etat, setEtat] = useState("");
  const [precision, setPrecision] = useState("");
  const [le, setLe] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function confirmer() {
    const saisie = { etat_retour: etat, precision: precision.trim(), ...(le ? { restitue_le: le } : {}) };
    const code = erreurRestitution(r.nature, saisie);
    if (code) {
      setErreur(t(`req.err.${code}`, { min: PRECISION_REQ_MIN }));
      return;
    }
    setErreur(null);
    setPending(true);
    try {
      await requisitionActions.restituer(r.id, saisie);
      notify(t("req.restituted"));
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("req.restituerTitle", { quoi: quoi(t, r) })}
      onClose={onClose}
      footer={
        <button type="button" className="ad-btn ad-btn--primary" disabled={pending} onClick={() => void confirmer()}>
          {t(pending ? "req.sending" : "req.restituer")}
        </button>
      }
    >
      <Field label={t("req.etatRetour")} wide>
        <Chips<string>
          label={t("req.etatRetour")}
          value={etat}
          onChange={setEtat}
          options={etatsRetourDe(r.nature).map((e) => ({ value: e, label: t(`req.e.${e}`) }))}
        />
      </Field>
      <Field label={t(ETATS_A_PRECISER.includes(etat) ? "req.precisionAutre" : "req.precision")} wide>
        <PhrasesRapides groupe="restitution" value={precision} onChange={setPrecision} maxLength={PRECISION_REQ_MAX} />
        <TexteDictable rows={2} maxLength={PRECISION_REQ_MAX} value={precision} onChange={setPrecision} />
      </Field>
      <Field label={t("req.restitueLe")} hint={t("req.restitueLeHint")}>
        <input className="pro-input" type="datetime-local" max={heureAlgerie()} value={le} onChange={(e) => setLe(e.target.value)} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
    </Drawer>
  );
}
