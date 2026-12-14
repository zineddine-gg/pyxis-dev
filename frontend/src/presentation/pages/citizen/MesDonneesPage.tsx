// Suite 4, tâche 27 : « Mes données » (loi 18-07, art. 34 et 35). Le citoyen voit tout ce que CADM garde sur lui,
// le télécharge en JSON, et demande une rectification ou un effacement (motifs prédéfinis + précision dictée).
// L'administrateur de la wilaya répond dans les 10 jours ; chaque consultation, export et demande est journalisé
// par le serveur.

import { useState, type FormEvent } from "react";
import { useI18n } from "../../../application/i18n";
import { errorMessage, useAsync } from "../../../application/useAsync";
import { confidentialiteApi, mesDonneesApi, type Libelle } from "../../../data/donneesApi";
import TexteDictable from "../../components/TexteDictable";
import { formatDateTime } from "../../format";
import "./MesDonneesPage.css";

const CHAMPS_COMPTE = [
  "nom_complet", "email", "telephone", "telephone2", "telephone_fixe", "role", "commune", "cree_le",
  "consentement_le", "derniere_connexion_le",
];
const CHAMPS_DATE = new Set(["cree_le", "consentement_le", "derniere_connexion_le"]);

export default function MesDonneesPage() {
  const { t, lang } = useI18n();
  const donnees = useAsync(() => mesDonneesApi.donnees(), []);
  const ref = useAsync(() => confidentialiteApi.referentiel(), []);
  const [exportErreur, setExportErreur] = useState<string | null>(null);
  const libelle = (l: Libelle | undefined, code: string) => (l ? (lang === "ar" ? l.ar : l.fr) : code);
  const date = (iso: string | number | boolean | null | undefined) =>
    typeof iso === "string" && iso ? formatDateTime(iso, lang) : "—";
  const d = donnees.data;

  async function exporter() {
    setExportErreur(null);
    try {
      await mesDonneesApi.exporter();
    } catch (err) {
      setExportErreur(errorMessage(err));
    }
  }

  return (
    <div className="mes-donnees">
      <header className="mes-donnees__head">
        <h1>{t("s4.md.title")}</h1>
        <p>{t("s4.md.lead")}</p>
        <button type="button" className="mes-donnees__btn" onClick={exporter}>{t("s4.md.export")}</button>
        {exportErreur && <p role="alert">{exportErreur}</p>}
      </header>
      {donnees.error && <p role="alert">{donnees.error}</p>}
      {d && (
        <>
          <section>
            <h2>{t("s4.md.compte")}</h2>
            <dl className="mes-donnees__compte">
              {CHAMPS_COMPTE.map((cle) => (
                <div key={cle}>
                  <dt>{t(`s4.champ.${cle}`)}</dt>
                  <dd>{CHAMPS_DATE.has(cle) ? date(d.compte[cle]) : (d.compte[cle] ?? "—")}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section>
            <h2>{t("s4.md.demandes")}</h2>
            <ListeDemandes demandes={d.demandes} libelle={libelle} referentiel={ref.data} date={date} />
            {ref.data && <NouvelleDemande referentiel={ref.data} libelle={libelle} onEnvoyee={donnees.reload} />}
          </section>

          <section>
            <h2>{t("s4.md.signalements")}</h2>
            {d.signalements.length === 0 ? <p>{t("s4.md.aucun")}</p> : (
              <ul className="mes-donnees__liste">
                {d.signalements.map((s) => (
                  <li key={String(s.id)}>
                    <b>#{String(s.id)}</b> · {date(s.cree_le)} · {String(s.commune ?? "")} · {String(s.statut)}
                    {s.anonymise_le ? ` · ${t("s4.md.anonymise")}` : ""}
                    {s.description ? <p>{String(s.description)}</p> : null}
                    {s.adresse ? <p>{String(s.adresse)}</p> : null}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section>
            <h2>{t("s4.md.notifications")}</h2>
            {d.notifications.length === 0 ? <p>{t("s4.md.aucun")}</p> : (
              <ul className="mes-donnees__liste">
                {d.notifications.map((n, i) => (
                  <li key={i}>{date(n.cree_le)} · {n.message}</li>
                ))}
              </ul>
            )}
          </section>

          {(d.accords_geolocalisation.length > 0 || d.positions.length > 0) && (
            <section>
              <h2>{t("s4.md.positions")}</h2>
              <ul className="mes-donnees__liste">
                {d.accords_geolocalisation.map((a, i) => (
                  <li key={`a${i}`}>{t("s4.md.accord", { debut: date(a.donne_le), fin: a.retire_le ? date(a.retire_le) : "—" })}</li>
                ))}
                {d.positions.map((p, i) => (
                  <li key={`p${i}`}>{date(p.releve_le)} · {p.latitude.toFixed(5)}, {p.longitude.toFixed(5)}</li>
                ))}
              </ul>
            </section>
          )}

          <section>
            <h2>{t("s4.md.actions")}</h2>
            {d.actions.length === 0 ? <p>{t("s4.md.aucun")}</p> : (
              <ul className="mes-donnees__liste">
                {d.actions.map((a, i) => (
                  <li key={i}>{date(a.date)} · {a.action} · {a.objet_type}{a.objet_id ? ` #${a.objet_id}` : ""}</li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  );
}

type Props = {
  libelle: (l: Libelle | undefined, code: string) => string;
};

function ListeDemandes({ demandes, referentiel, libelle, date }: Props & {
  demandes: { id: number; type: string; motif: string; etat: string; cree_le: string; echeance: string; motif_refus: string | null; reponse_precision: string | null }[];
  referentiel: ReturnType<typeof useAsync<Awaited<ReturnType<typeof confidentialiteApi.referentiel>>>>["data"];
  date: (iso: string | null) => string;
}) {
  const { t } = useI18n();
  if (demandes.length === 0) return <p>{t("s4.md.aucun")}</p>;
  return (
    <ul className="mes-donnees__liste">
      {demandes.map((dm) => (
        <li key={dm.id}>
          <b>{libelle(referentiel?.types.find((x) => x.code === dm.type), dm.type)}</b>
          {" · "}{libelle(referentiel?.motifs[dm.type]?.find((x) => x.code === dm.motif), dm.motif)}
          {" · "}{t(`s4.etat.${dm.etat}`)} · {date(dm.cree_le)}
          {dm.etat === "ouverte" && <p>{t("s4.md.echeance", { date: date(dm.echeance) })}</p>}
          {dm.motif_refus && (
            <p>
              {t("s4.md.refus")} : {libelle(referentiel?.motifs_refus.find((x) => x.code === dm.motif_refus), dm.motif_refus)}
            </p>
          )}
          {dm.reponse_precision && <p>{dm.reponse_precision}</p>}
        </li>
      ))}
    </ul>
  );
}

function NouvelleDemande({ referentiel, libelle, onEnvoyee }: Props & {
  referentiel: Awaited<ReturnType<typeof confidentialiteApi.referentiel>>;
  onEnvoyee: () => void;
}) {
  const { t } = useI18n();
  const [type, setType] = useState("");
  const [motif, setMotif] = useState("");
  const [precision, setPrecision] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const valide = type !== "" && motif !== "" && (motif !== "autre" || precision.trim().length >= 3);

  async function envoyer(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    setPending(true);
    try {
      await mesDonneesApi.demander(type, motif, precision.trim());
      setMessage(t("s4.md.envoyee", { d: 10 }));
      setType("");
      setMotif("");
      setPrecision("");
      onEnvoyee();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="mes-donnees__form" onSubmit={envoyer}>
      <h3>{t("s4.md.nouvelle")}</h3>
      <label>
        {t("s4.md.type")}
        <select value={type} onChange={(e) => { setType(e.target.value); setMotif(""); }} required>
          <option value="" />
          {referentiel.types.map((x) => <option key={x.code} value={x.code}>{libelle(x, x.code)}</option>)}
        </select>
      </label>
      {type && (
        <label>
          {t("s4.md.motif")}
          <select value={motif} onChange={(e) => setMotif(e.target.value)} required>
            <option value="" />
            {(referentiel.motifs[type] ?? []).map((x) => <option key={x.code} value={x.code}>{libelle(x, x.code)}</option>)}
          </select>
        </label>
      )}
      {type === "effacement" && <p className="mes-donnees__avert">{t("s4.md.effacementAvertit")}</p>}
      <label>
        {t("s4.md.precision")}
        <TexteDictable rows={2} maxLength={1000} value={precision} onChange={setPrecision} />
      </label>
      {erreur && <p role="alert">{erreur}</p>}
      {message && <p role="status">{message}</p>}
      <button type="submit" className="mes-donnees__btn" disabled={!valide || pending}>{t("s4.md.envoyer")}</button>
    </form>
  );
}
