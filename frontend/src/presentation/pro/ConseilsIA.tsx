// Suite 6, tâche 44 : panneau « Conseils de l'IA », dans la console du plan, les évacuations, le tableau du PCF, la
// rédaction du plan ORSEC et le rapport de levée. Aide à la décision : le bandeau le dit en permanence, et aucun
// bouton du panneau ne change le plan. Chaque conseil mène à la page où l'humain agit lui-même.
// - La demande part dans la file du serveur : les faits et les anomalies des règles s'affichent tout de suite, puis
//   l'étape du calcul (flux SSE) avec un bouton Arrêter, puis les conseils.
// - 3 conseils au plus d'abord, les autres repliés. « Pourquoi ? » montre les faits cités et le texte officiel (ou
//   « choix de l'application » quand aucun texte ne le dit).
// - Avis Utile / Pas utile : motif choisi dans une liste (et précision dictée si on veut), jamais de texte libre seul.
//   L'avis est anonyme dans les statistiques et le journal.
// - EXERCICE affiché partout pour un plan d'exercice. Tout en français et en arabe (sens de lecture de la langue).
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { useI18n } from "../../application/i18n";
import { errorMessage } from "../../application/useAsync";
import {
  conseilApi,
  suivreCalcul,
  type Avis,
  type CalculConseil,
  type CasConseil,
  type ChoixConseils,
  type Conseil,
  type EtapeFlux,
} from "../../data/conseilApi";
import TexteDictable from "../components/TexteDictable";
import "./conseilsIA.css";

const PREMIERS = 3;
const ACTIFS = ["en_attente", "en_cours"];

type Props = {
  planId?: number;
  planOrsecId?: number;
  /** Cas proposés sur cette page, dans l'ordre des boutons. */
  cas: CasConseil[];
  exercice?: boolean;
};

/** Lot 1 (18/12, décision du chef de projet) : pendant un exercice (plan d'exercice non levé), l'IA d'aide est muette ;
 *  le serveur refuse aussi (409). Seuls les retours après la levée (« après la levée », « après l'exercice ») restent. */
export function ConseilsIA(props: Props) {
  const { t } = useI18n();
  const apresCoup = props.cas.some((c) => c === "apres_levee" || c === "apres_exercice");
  if (props.exercice && !apresCoup) {
    return (
      <p className="pro-banner tone-info is-compact" role="status">
        {t("lot1.ia.muette")}
      </p>
    );
  }
  return <ConseilsIAActif {...props} />;
}

function ConseilsIAActif({ planId, planOrsecId, cas, exercice = false }: Props) {
  const { t, lang } = useI18n();
  const [choix, setChoix] = useState<ChoixConseils | null>(null);
  const [calcul, setCalcul] = useState<CalculConseil | null>(null);
  const [etape, setEtape] = useState<EtapeFlux | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);
  const [hypothese, setHypothese] = useState("");
  const [precision, setPrecision] = useState("");
  const fermer = useRef<(() => void) | null>(null);
  const relecture = useRef<number | undefined>(undefined);

  useEffect(() => {
    let vivant = true;
    conseilApi
      .choix(lang)
      .then((c) => vivant && setChoix(c))
      .catch(() => vivant && setChoix(null));
    return () => {
      vivant = false;
    };
  }, [lang]);

  const arreterSuivi = useCallback(() => {
    fermer.current?.();
    fermer.current = null;
    window.clearInterval(relecture.current);
  }, []);
  useEffect(() => arreterSuivi, [arreterSuivi]);

  const relire = useCallback(
    async (id: number) => {
      try {
        const lu = await conseilApi.lire(id, lang);
        setCalcul((avant) => ({ ...lu, immediat: avant?.immediat }));
        if (!ACTIFS.includes(lu.etat)) arreterSuivi();
      } catch (err) {
        setErreur(errorMessage(err));
        arreterSuivi();
      }
    },
    [lang, arreterSuivi],
  );

  const suivre = useCallback(
    (id: number) => {
      arreterSuivi();
      fermer.current = suivreCalcul(
        id,
        (e) => setEtape(e),
        () => void relire(id),
        // Flux coupé (proxy, réseau) : relecture toutes les 3 secondes jusqu'à la fin.
        () => {
          window.clearInterval(relecture.current);
          relecture.current = window.setInterval(() => void relire(id), 3000);
        },
      );
    },
    [arreterSuivi, relire],
  );

  async function demander(c: CasConseil) {
    setErreur(null);
    setEtape(null);
    setEnvoi(true);
    try {
      const d = await conseilApi.demander({ planId, planOrsecId }, c, lang, hypothese, precision);
      setCalcul(d);
      if (ACTIFS.includes(d.etat)) suivre(d.id);
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setEnvoi(false);
    }
  }

  async function arreter() {
    if (!calcul) return;
    try {
      const d = await conseilApi.arreter(calcul.id, lang);
      setCalcul((avant) => ({ ...d, immediat: avant?.immediat }));
      arreterSuivi();
    } catch (err) {
      setErreur(errorMessage(err));
    }
  }

  const libelleCas = (code: string) => choix?.cas.find((c) => c.code === code)?.libelle ?? code;
  const enCours = calcul && ACTIFS.includes(calcul.etat);
  const etSi = cas.includes("et_si");
  const mention = exercice || calcul?.exercice;

  return (
    <section className="cia" dir={lang === "ar" ? "rtl" : "ltr"} lang={lang} aria-labelledby="cia-titre">
      <header className="cia-tete">
        <h2 id="cia-titre" className="cia-titre">
          {t("cia.titre")}
        </h2>
        {mention && <span className="cia-exercice">{t("s6.exercice")}</span>}
      </header>
      <p className="cia-bandeau" role="note">
        {t("cia.bandeau")}
      </p>

      <div className="cia-cas" role="group" aria-label={t("cia.demander")}>
        {cas
          .filter((c) => c !== "et_si")
          .map((c) => (
            <button key={c} type="button" className="rc-btn rc-btn--soft" disabled={envoi || !!enCours} onClick={() => void demander(c)}>
              {libelleCas(c)}
            </button>
          ))}
      </div>

      {etSi && choix && (
        <details className="cia-etsi">
          <summary>{libelleCas("et_si")}</summary>
          <label className="cia-champ">
            <span>{t("cia.hypothese")}</span>
            <select value={hypothese} onChange={(e) => setHypothese(e.target.value)}>
              <option value="">{t("cia.hypothese.choisir")}</option>
              {choix.hypotheses.map((h) => (
                <option key={h.code} value={h.code}>
                  {h.libelle}
                </option>
              ))}
            </select>
          </label>
          {hypothese === "autre" && (
            <label className="cia-champ">
              <span>{t("cia.precision")}</span>
              <TexteDictable value={precision} onChange={setPrecision} maxLength={300} rows={2} />
            </label>
          )}
          <button
            type="button"
            className="rc-btn rc-btn--soft"
            disabled={envoi || !!enCours || !hypothese || (hypothese === "autre" && !precision.trim())}
            onClick={() => void demander("et_si")}
          >
            {t("cia.etsi.lancer")}
          </button>
        </details>
      )}

      {erreur && (
        <p className="pro-banner tone-danger is-compact" role="alert">
          {erreur}
        </p>
      )}

      {calcul && <Immediat calcul={calcul} />}

      {calcul && enCours && (
        <div className="cia-attente" role="status" aria-live="polite">
          <span className="cia-roue" aria-hidden="true" />
          <span>
            {etape?.etape_libelle ?? calcul.etape_libelle}
            {(etape?.position ?? calcul.position) ? ` · ${t("cia.position", { n: etape?.position ?? calcul.position ?? 0 })}` : ""}
          </span>
          <button type="button" className="rc-btn rc-btn--ghost" onClick={() => void arreter()}>
            {t("cia.arreter")}
          </button>
        </div>
      )}

      {calcul && !enCours && <Resultat calcul={calcul} onRecalculer={() => void demander(calcul.cas)} onAvis={setCalcul} />}
    </section>
  );
}

function Immediat({ calcul }: { calcul: CalculConseil }) {
  const { t } = useI18n();
  const anomalies = calcul.immediat?.anomalies ?? [];
  const faits = calcul.immediat?.dossier?.faits ?? [];
  if (!anomalies.length && !faits.length) return null;
  return (
    <div className="cia-immediat">
      {anomalies.length > 0 && (
        <>
          <h3 className="cia-h3">{t("cia.anomalies", { n: anomalies.length })}</h3>
          <ul className="cia-liste">
            {anomalies.slice(0, 5).map((a) => (
              <li key={a.id} dir="auto">
                {a.texte}
              </li>
            ))}
          </ul>
        </>
      )}
      {faits.length > 0 && (
        <details>
          <summary>{t("cia.faits", { n: faits.length })}</summary>
          <ul className="cia-liste">
            {faits.map((f) => (
              <li key={f.id} dir="auto">
                <span className="cia-fait-id">{f.id}</span> {f.texte}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function Resultat({
  calcul,
  onRecalculer,
  onAvis,
}: {
  calcul: CalculConseil;
  onRecalculer: () => void;
  onAvis: (c: CalculConseil) => void;
}) {
  const { t } = useI18n();
  const tous = [...calcul.conseils, ...calcul.options.flatMap((o) => o.conseils)];
  const premiers = calcul.conseils.slice(0, PREMIERS);
  const autres = calcul.conseils.slice(PREMIERS);
  const majAvis = (numero: string, avis: Avis) => onAvis({ ...calcul, avis: { ...(calcul.avis ?? {}), [numero]: avis } });
  return (
    <div className="cia-resultat">
      <p className="cia-situation">
        {calcul.cas_libelle}
        {calcul.situation ? ` · ${calcul.situation}` : ""}
        {calcul.mention ? ` · ${calcul.mention}` : ""}
      </p>
      {calcul.situation_changee && (
        <p className="pro-banner tone-warning is-compact" role="status">
          {t("cia.changee")}{" "}
          <button type="button" className="rc-btn rc-btn--ghost" onClick={onRecalculer}>
            {t("cia.recalculer")}
          </button>
        </p>
      )}
      {calcul.erreur_message && (
        <p className="pro-banner tone-info is-compact" role="status">
          {calcul.erreur_message}
        </p>
      )}
      {calcul.etat === "arrete" && <p className="cia-note">{t("cia.arrete")}</p>}
      {calcul.message && (
        <div className="cia-vide">
          <p>{calcul.message}</p>
          {calcul.manque.length > 0 && (
            <ul className="cia-liste">
              {calcul.manque.map((m) => (
                <li key={m} dir="auto">
                  {m}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      <ol className="cia-conseils">
        {premiers.map((c) => (
          <CarteConseil key={c.numero} calculId={calcul.id} conseil={c} avis={calcul.avis?.[c.numero]} onAvis={majAvis} />
        ))}
      </ol>
      {autres.length > 0 && (
        <details className="cia-autres">
          <summary>{t("cia.autres", { n: autres.length })}</summary>
          <ol className="cia-conseils" start={PREMIERS + 1}>
            {autres.map((c) => (
              <CarteConseil key={c.numero} calculId={calcul.id} conseil={c} avis={calcul.avis?.[c.numero]} onAvis={majAvis} />
            ))}
          </ol>
        </details>
      )}
      {calcul.options.map((o) => (
        <section key={o.numero} className="cia-option">
          <h3 className="cia-h3" dir="auto">
            {o.titre}
          </h3>
          <p className="cia-note" dir="auto">
            {o.hypothese}
          </p>
          <ol className="cia-conseils">
            {o.conseils.map((c) => (
              <CarteConseil key={c.numero} calculId={calcul.id} conseil={c} avis={calcul.avis?.[c.numero]} onAvis={majAvis} />
            ))}
          </ol>
        </section>
      ))}
      {calcul.constats.length > 0 && (
        <ul className="cia-constats">
          {calcul.constats.map((k) => (
            <li key={k.numero} className={`cia-constat is-${k.type}`}>
              <strong>{t(k.type === "point_fort" ? "cia.pointFort" : "cia.aAmeliorer")}</strong>{" "}
              <span dir="auto">{k.texte}</span>
              <Pourquoi faits={k.faits} texte={k.texte_officiel} />
            </li>
          ))}
        </ul>
      )}
      {tous.length > 0 && <p className="cia-note">{t("cia.rien.automatique")}</p>}
    </div>
  );
}

function Pourquoi({ faits, texte }: { faits: Conseil["faits"]; texte: Conseil["texte_officiel"] }) {
  const { t } = useI18n();
  return (
    <details className="cia-pourquoi">
      <summary>{t("cia.pourquoi")}</summary>
      <ul className="cia-liste">
        {faits.map((f) => (
          <li key={f.id} dir="auto">
            <span className="cia-fait-id">{f.id}</span> {f.texte ?? ""}
          </li>
        ))}
      </ul>
      {texte ? (
        <blockquote className="cia-texte" dir="auto">
          <cite>
            {texte.titre}, {texte.article}
          </cite>
          <p>{texte.extrait}</p>
        </blockquote>
      ) : (
        <p className="cia-note">{t("cia.choixApplication")}</p>
      )}
    </details>
  );
}

function CarteConseil({
  calculId,
  conseil: c,
  avis,
  onAvis,
}: {
  calculId: number;
  conseil: Conseil;
  avis?: Avis;
  onAvis: (numero: string, avis: Avis) => void;
}) {
  const { t } = useI18n();
  return (
    <li className={`cia-conseil is-${c.urgence}`}>
      <div className="cia-conseil-tete">
        <strong>{c.action_libelle}</strong>
        {c.module ? <span className="cia-pastille">M{c.module}</span> : null}
        <span className="cia-pastille">{c.urgence_libelle}</span>
        <span className="cia-pastille">{c.qui_libelle}</span>
        {c.exercice && <span className="cia-exercice">{t("s6.exercice")}</span>}
      </div>
      <p dir="auto">{c.raison}</p>
      {c.a_verifier && (
        <p className="cia-note" dir="auto">
          {t("cia.aVerifier")} {c.a_verifier}
        </p>
      )}
      <p className="cia-note">{t("cia.confiance", { niveau: c.confiance_libelle })}</p>
      <Pourquoi faits={c.faits} texte={c.texte_officiel} />
      <div className="cia-conseil-pied">
        {c.page && (
          <Link className="rc-btn rc-btn--soft" to={c.page}>
            {t("cia.ouvrirPage")}
          </Link>
        )}
        <AvisConseil calculId={calculId} numero={c.numero} avis={avis} onAvis={onAvis} />
      </div>
    </li>
  );
}

function AvisConseil({
  calculId,
  numero,
  avis,
  onAvis,
}: {
  calculId: number;
  numero: string;
  avis?: Avis;
  onAvis: (numero: string, avis: Avis) => void;
}) {
  const { t, lang } = useI18n();
  const [ouvert, setOuvert] = useState(false);
  const [motifs, setMotifs] = useState<ChoixConseils["motifs_pas_utile"]>([]);
  const [motif, setMotif] = useState("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);

  async function envoyer(utile: boolean, code: string | null) {
    setErreur(null);
    try {
      await conseilApi.avis(calculId, numero, utile, code, utile ? "" : precision);
      onAvis(numero, { utile, motif_code: code });
      setOuvert(false);
    } catch (err) {
      setErreur(errorMessage(err));
    }
  }

  async function ouvrir() {
    setOuvert(true);
    if (!motifs.length) {
      try {
        setMotifs((await conseilApi.choix(lang)).motifs_pas_utile);
      } catch (err) {
        setErreur(errorMessage(err));
      }
    }
  }

  if (avis && !ouvert) {
    return (
      <span className="cia-avis-fait" role="status">
        {t(avis.utile ? "cia.avis.merciUtile" : "cia.avis.merciPasUtile")}
      </span>
    );
  }
  return (
    <div className="cia-avis">
      <button type="button" className="rc-btn rc-btn--ghost" aria-pressed={avis?.utile === true} onClick={() => void envoyer(true, null)}>
        {t("cia.avis.utile")}
      </button>
      <button type="button" className="rc-btn rc-btn--ghost" aria-expanded={ouvert} onClick={() => void ouvrir()}>
        {t("cia.avis.pasUtile")}
      </button>
      {ouvert && (
        <fieldset className="cia-motifs">
          <legend>{t("cia.avis.motif")}</legend>
          {motifs.map((m) => (
            <label key={m.code} className="cia-motif">
              <input type="radio" name={`motif-${calculId}-${numero}`} value={m.code} checked={motif === m.code} onChange={() => setMotif(m.code)} />
              {m.libelle}
            </label>
          ))}
          <TexteDictable value={precision} onChange={setPrecision} maxLength={200} rows={2} placeholder={t("cia.avis.precision")} />
          <button type="button" className="rc-btn rc-btn--soft" disabled={!motif} onClick={() => void envoyer(false, motif)}>
            {t("cia.avis.envoyer")}
          </button>
        </fieldset>
      )}
      {erreur && (
        <p className="pro-banner tone-danger is-compact" role="alert">
          {erreur}
        </p>
      )}
    </div>
  );
}
