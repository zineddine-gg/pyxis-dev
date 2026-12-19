// Suite 4, tâche 27 : l'administrateur de la wilaya suit les demandes de rectification ou d'effacement des citoyens
// (réponse dans les 10 jours, loi 25-11 ; rappel deux jours avant, puis signalement du retard) et tient le
// registre des violations de données (art. 38 et 43). Motifs prédéfinis + précision dictée, jamais de texte libre
// seul. Le serveur contrôle les droits (donnees:gerer, wilaya de l'administrateur) et journalise chaque action.

import { useState } from "react";
import { useI18n } from "../../../application/i18n";
import { errorMessage, useAsync } from "../../../application/useAsync";
import {
  confidentialiteApi,
  donneesAdminApi,
  type DemandeDroitsAdmin,
  type Libelle,
  type ReferentielDonnees,
  type Violation,
  type ViolationInput,
} from "../../../data/donneesApi";
import TexteDictable from "../../components/TexteDictable";
import { formatDate, formatDateTime } from "../../format";
import { useToast } from "../useToast";
import { Badge, Chips, Drawer, Empty, Field, PageHead, Panel } from "../ui";
import { useConfirmer } from "../useConfirmer";

type Filtre = "ouverte" | "toutes";

function useLibelle() {
  const { lang } = useI18n();
  return (liste: Libelle[] | undefined, code: string | null) => {
    if (!code) return "";
    const l = liste?.find((x) => x.code === code);
    return l ? (lang === "ar" ? l.ar : l.fr) : code;
  };
}

export default function DonneesPersonnellesPage() {
  const { t } = useI18n();
  const ref = useAsync(() => confidentialiteApi.referentiel(), []);
  return (
    <div className="ad-page">
      <PageHead title={t("s4.ad.title")} lead={t("s4.ad.lead")} />
      {ref.error && <p className="pro-banner tone-danger is-compact">{ref.error}</p>}
      {ref.data && (
        <>
          <Demandes referentiel={ref.data} />
          <Violations referentiel={ref.data} />
        </>
      )}
    </div>
  );
}

function Demandes({ referentiel }: { referentiel: ReferentielDonnees }) {
  const { t, lang } = useI18n();
  const libelle = useLibelle();
  const [filtre, setFiltre] = useState<Filtre>("ouverte");
  const demandes = useAsync(() => donneesAdminApi.demandes(filtre === "ouverte" ? "ouverte" : undefined), [filtre]);
  const [ouverte, setOuverte] = useState<DemandeDroitsAdmin | null>(null);
  const rows = demandes.data ?? [];

  return (
    <Panel title={t("s4.ad.demandes")}>
      <Chips
        label={t("s4.ad.demandes")}
        value={filtre}
        onChange={setFiltre}
        options={[{ value: "ouverte", label: t("s4.ad.ouvertes") }, { value: "toutes", label: t("s4.ad.toutes") }]}
      />
      {demandes.error && <p className="pro-banner tone-danger is-compact">{demandes.error}</p>}
      {demandes.data && rows.length === 0 && <Empty>{t("s4.ad.vide")}</Empty>}
      {rows.length > 0 && (
        <div className="ad-table-wrap">
          <table className="ad-table">
            <thead>
              <tr>
                <th>{t("s4.ad.date")}</th><th>{t("s4.ad.demandeur")}</th><th>{t("s4.md.type")}</th>
                <th>{t("s4.md.motif")}</th><th>{t("s4.ad.echeance")}</th><th />
              </tr>
            </thead>
            <tbody>
              {rows.map((d) => (
                <tr key={d.id}>
                  <td>{formatDateTime(d.cree_le, lang)}</td>
                  <td>{d.demandeur}{d.commune ? ` (${d.commune})` : ""}</td>
                  <td>{libelle(referentiel.types, d.type)}</td>
                  <td>{libelle(referentiel.motifs[d.type], d.motif)}</td>
                  <td>
                    {d.etat === "ouverte" ? formatDateTime(d.echeance, lang) : <Badge tone="neutral">{t(`s4.etat.${d.etat}`)}</Badge>}
                    {d.etat === "ouverte" && d.en_retard && <> <Badge tone="danger">{t("s4.ad.retard")}</Badge></>}
                  </td>
                  <td>
                    {d.etat === "ouverte" && (
                      <button type="button" className="ad-btn ad-btn--primary" onClick={() => setOuverte(d)}>{t("s4.ad.traiter")}</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {ouverte && (
        <DecisionDrawer
          demande={ouverte}
          referentiel={referentiel}
          onClose={() => setOuverte(null)}
          onDone={() => { setOuverte(null); demandes.reload(); }}
        />
      )}
    </Panel>
  );
}

function DecisionDrawer({ demande, referentiel, onClose, onDone }: {
  demande: DemandeDroitsAdmin;
  referentiel: ReferentielDonnees;
  onClose: () => void;
  onDone: () => void;
}) {
  const confirmer = useConfirmer();
  const { t, lang } = useI18n();
  const libelle = useLibelle();
  const { notify } = useToast();
  const [refus, setRefus] = useState(false);
  const [motifRefus, setMotifRefus] = useState("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const refusValide = motifRefus !== "" && (motifRefus !== "autre" || precision.trim().length >= 3);

  async function decider(decision: "faite" | "refusee") {
    if (decision === "faite" && demande.type === "effacement"
      && !(await confirmer(t("s4.ad.confirmEffacement", { nom: demande.demandeur }), { danger: true }))) return;
    setErreur(null);
    setPending(true);
    try {
      const res = await donneesAdminApi.decider(demande.id, decision, decision === "refusee" ? motifRefus : null, precision.trim());
      notify(res.signalements_gardes > 0 ? t("s4.ad.gardes", { n: res.signalements_gardes }) : t("s4.ad.traitee"));
      onDone();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer title={`${libelle(referentiel.types, demande.type)} — ${demande.demandeur}`} onClose={onClose}>
      <p>{libelle(referentiel.motifs[demande.type], demande.motif)}</p>
      {demande.precision && <p>{demande.precision}</p>}
      <p>{t("s4.ad.echeance")} : {formatDateTime(demande.echeance, lang)} {demande.en_retard && <Badge tone="danger">{t("s4.ad.retard")}</Badge>}</p>
      {demande.type === "effacement" && <p>{t("s4.md.effacementAvertit")}</p>}
      {refus && (
        <Field label={t("s4.ad.motifRefus")}>
          <select className="pro-input" value={motifRefus} onChange={(e) => setMotifRefus(e.target.value)}>
            <option value="" />
            {referentiel.motifs_refus.map((m) => <option key={m.code} value={m.code}>{libelle(referentiel.motifs_refus, m.code)}</option>)}
          </select>
        </Field>
      )}
      <Field label={t("s4.ad.reponse")}>
        <TexteDictable rows={2} maxLength={1000} value={precision} onChange={setPrecision} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
      <div className="pro-form__actions">
        {!refus && (
          <button type="button" className="ad-btn ad-btn--primary" disabled={pending} onClick={() => decider("faite")}>{t("s4.ad.faite")}</button>
        )}
        {!refus && <button type="button" className="ad-btn" disabled={pending} onClick={() => setRefus(true)}>{t("s4.ad.refuser")}</button>}
        {refus && (
          <button type="button" className="ad-btn ad-btn--primary" disabled={pending || !refusValide} onClick={() => decider("refusee")}>
            {t("s4.ad.refuser")}
          </button>
        )}
      </div>
    </Drawer>
  );
}

const VIDE: ViolationInput = {
  date_violation: "",
  nature: "",
  nature_precision: null,
  personnes_touchees: 0,
  mesures: [],
  mesures_precision: null,
  autorite_prevenue: false,
  autorite_prevenue_le: null,
};

function Violations({ referentiel }: { referentiel: ReferentielDonnees }) {
  const { t, lang } = useI18n();
  const libelle = useLibelle();
  const violations = useAsync(() => donneesAdminApi.violations(), []);
  const [edition, setEdition] = useState<{ id: number | null; v: ViolationInput } | null>(null);
  const rows = violations.data ?? [];

  return (
    <Panel
      title={t("s4.viol.title")}
      action={<button type="button" className="ad-btn ad-btn--primary" onClick={() => setEdition({ id: null, v: VIDE })}>{t("s4.viol.ajouter")}</button>}
    >
      {violations.error && <p className="pro-banner tone-danger is-compact">{violations.error}</p>}
      {violations.data && rows.length === 0 && <Empty>{t("s4.viol.vide")}</Empty>}
      {rows.length > 0 && (
        <div className="ad-table-wrap">
          <table className="ad-table">
            <thead>
              <tr>
                <th>{t("s4.viol.date")}</th><th>{t("s4.viol.nature")}</th><th>{t("s4.viol.personnes")}</th>
                <th>{t("s4.viol.mesures")}</th><th>{t("s4.viol.autorite")}</th><th />
              </tr>
            </thead>
            <tbody>
              {rows.map((v: Violation) => (
                <tr key={v.id}>
                  <td>{formatDate(v.date_violation, lang)}</td>
                  <td>{libelle(referentiel.natures_violation, v.nature)}{v.nature_precision ? ` : ${v.nature_precision}` : ""}</td>
                  <td>{v.personnes_touchees}</td>
                  <td>{v.mesures.map((m) => libelle(referentiel.mesures_violation, m)).join(", ")}</td>
                  <td>
                    {v.autorite_prevenue ? `${t("s4.viol.oui")}${v.autorite_prevenue_le ? ` (${formatDate(v.autorite_prevenue_le, lang)})` : ""}` : t("s4.viol.non")}
                  </td>
                  <td>
                    <button type="button" className="ad-btn" onClick={() => setEdition({ id: v.id, v: { ...v } })}>{t("s4.viol.modifier")}</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {edition && (
        <ViolationDrawer
          initiale={edition}
          referentiel={referentiel}
          onClose={() => setEdition(null)}
          onDone={() => { setEdition(null); violations.reload(); }}
        />
      )}
    </Panel>
  );
}

function ViolationDrawer({ initiale, referentiel, onClose, onDone }: {
  initiale: { id: number | null; v: ViolationInput };
  referentiel: ReferentielDonnees;
  onClose: () => void;
  onDone: () => void;
}) {
  const { t } = useI18n();
  const libelle = useLibelle();
  const { notify } = useToast();
  const [v, setV] = useState<ViolationInput>(initiale.v);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const maj = (changes: Partial<ViolationInput>) => setV((cur) => ({ ...cur, ...changes }));
  const basculer = (m: string) => maj({ mesures: v.mesures.includes(m) ? v.mesures.filter((x) => x !== m) : [...v.mesures, m] });

  async function enregistrer() {
    setErreur(null);
    setPending(true);
    const corps: ViolationInput = {
      ...v,
      nature_precision: v.nature_precision?.trim() || null,
      mesures_precision: v.mesures_precision?.trim() || null,
      autorite_prevenue_le: v.autorite_prevenue ? v.autorite_prevenue_le || null : null,
    };
    try {
      if (initiale.id === null) await donneesAdminApi.ajouterViolation(corps);
      else await donneesAdminApi.modifierViolation(initiale.id, corps);
      notify(t("s4.viol.enregistree"));
      onDone();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={initiale.id === null ? t("s4.viol.ajouter") : t("s4.viol.modifier")}
      onClose={onClose}
      footer={
        <div className="pro-form__actions">
          <button type="button" className="ad-btn ad-btn--primary" disabled={pending} onClick={enregistrer}>{t("s4.viol.enregistrer")}</button>
          <button type="button" className="ad-btn" onClick={onClose}>{t("s4.viol.annuler")}</button>
        </div>
      }
    >
      <div className="pro-form">
        <Field label={t("s4.viol.date")}>
          <input className="pro-input" type="date" required value={v.date_violation} onChange={(e) => maj({ date_violation: e.target.value })} />
        </Field>
        <Field label={t("s4.viol.nature")}>
          <select className="pro-input" value={v.nature} onChange={(e) => maj({ nature: e.target.value })}>
            <option value="" />
            {referentiel.natures_violation.map((n) => <option key={n.code} value={n.code}>{libelle(referentiel.natures_violation, n.code)}</option>)}
          </select>
        </Field>
        <Field label={t("s4.viol.naturePrecision")} wide>
          <TexteDictable rows={2} maxLength={1000} value={v.nature_precision ?? ""} onChange={(x) => maj({ nature_precision: x })} />
        </Field>
        <Field label={t("s4.viol.personnes")}>
          <input className="pro-input" type="number" min={0} value={v.personnes_touchees} onChange={(e) => maj({ personnes_touchees: Number(e.target.value) })} />
        </Field>
        <fieldset className="is-wide">
          <legend>{t("s4.viol.mesures")}</legend>
          {referentiel.mesures_violation.map((m) => (
            <label key={m.code} className="pro-check">
              <input type="checkbox" checked={v.mesures.includes(m.code)} onChange={() => basculer(m.code)} />
              {libelle(referentiel.mesures_violation, m.code)}
            </label>
          ))}
        </fieldset>
        <Field label={t("s4.viol.mesuresPrecision")} wide>
          <TexteDictable rows={2} maxLength={1000} value={v.mesures_precision ?? ""} onChange={(x) => maj({ mesures_precision: x })} />
        </Field>
        <Field label={t("s4.viol.autorite")}>
          <select className="pro-input" value={v.autorite_prevenue ? "oui" : "non"} onChange={(e) => maj({ autorite_prevenue: e.target.value === "oui" })}>
            <option value="non">{t("s4.viol.non")}</option>
            <option value="oui">{t("s4.viol.oui")}</option>
          </select>
        </Field>
        {v.autorite_prevenue && (
          <Field label={t("s4.viol.autoriteLe")}>
            <input className="pro-input" type="date" value={v.autorite_prevenue_le ?? ""} onChange={(e) => maj({ autorite_prevenue_le: e.target.value })} />
          </Field>
        )}
      </div>
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
    </Drawer>
  );
}
