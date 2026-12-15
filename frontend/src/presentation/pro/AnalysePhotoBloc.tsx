// Suite 5, tâche 34 : bloc « Ce que l'IA voit sur la photo », sous la photo de la fiche du signalement (côté
// Protection civile et modules alertés). Une aide à la vérification seulement : le bloc ne pré-remplit rien et ne
// bloque jamais Confirmer ou Rejeter. L'avis se donne par des choix prédéfinis ; la précision est facultative et dictable.

import { useState } from "react";
import { analysePhotoActions, useAnalysePhoto } from "../../application/analysePhoto";
import { useI18n } from "../../application/i18n";
import { errorMessage } from "../../application/useAsync";
import {
  AVIS,
  MOTIFS_AVIS,
  PRECISION_MAX,
  elementsTries,
  enAttente,
  erreurAvis,
  type AnalysePhoto,
  type AvisCode,
} from "../../domain/analysePhoto";
import TexteDictable from "../components/TexteDictable";
import { Dl, Field } from "./ui";
import { useToast } from "./useToast";
import "./analysePhoto.css";

type Traduire = (cle: string, vars?: Record<string, string | number>) => string;

/** Libellé d'un code dans la langue de l'écran ; le code lui-même si la clé manque. */
function libelle(t: Traduire, cle: string, repli: string): string {
  const texte = t(cle);
  return texte === cle ? repli : texte;
}

export default function AnalysePhotoBloc({
  signalementId,
  aPhoto,
  categorie,
  categorieLibelle,
}: {
  signalementId: number;
  aPhoto: boolean;
  categorie: string;
  categorieLibelle: string;
}) {
  const { t } = useI18n();
  const { data: analyse, error, setData } = useAnalysePhoto(signalementId, aPhoto);
  // Rien à afficher : fonction désactivée, pas d'analyse, ou compte qui ne la lit pas.
  if (!aPhoto || analyse === null || (analyse === undefined && !error)) return null;
  if (error || !analyse) return <p className="pro-banner tone-danger is-compact">{error}</p>;
  const typeDeclare = libelle(t, `cat.${categorie}`, categorieLibelle);

  return (
    <section className="analyse-photo" aria-labelledby={`ap-titre-${signalementId}`}>
      <h3 className="op-h3" id={`ap-titre-${signalementId}`}>{t("ap.titre")}</h3>
      <p className="analyse-photo__mention">{t("ap.mention")}</p>
      {enAttente(analyse.etat) && (
        <p className="analyse-photo__etat" role="status">
          <span className="analyse-photo__pulse" aria-hidden="true" /> {t("ap.enAttente")}
        </p>
      )}
      {analyse.etat === "echec" && <Echec analyse={analyse} onRelance={(a) => setData(() => a)} />}
      {analyse.etat === "terminee" && analyse.resultat && (
        <>
          <Resultat analyse={analyse} typeDeclare={typeDeclare} />
          {(analyse.peut_donner_avis || analyse.avis) && (
            <AvisPco analyse={analyse} onEnregistre={(a) => setData(() => a)} />
          )}
        </>
      )}
    </section>
  );
}

function Echec({ analyse, onRelance }: { analyse: AnalysePhoto; onRelance: (a: AnalysePhoto) => void }) {
  const { t } = useI18n();
  const { notify } = useToast();
  const [pending, setPending] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const raison = libelle(t, `ap.erreur.${analyse.erreur ?? "inconnue"}`, t("ap.erreur.inconnue"));
  return (
    <div className="analyse-photo__echec">
      <p role="status">{t("ap.echec", { raison })}</p>
      {analyse.peut_relancer && (
        <button
          type="button"
          className="rc-btn rc-btn--soft"
          disabled={pending}
          onClick={() => {
            setPending(true);
            setErr(null);
            analysePhotoActions
              .relancer(analyse.signalement_id)
              .then((a) => {
                onRelance(a);
                notify(t("ap.relance"));
              })
              .catch((e: unknown) => setErr(errorMessage(e)))
              .finally(() => setPending(false));
          }}
        >
          {t("ap.relancer")}
        </button>
      )}
      {err && <p className="pro-banner tone-danger is-compact">{err}</p>}
    </div>
  );
}

function Resultat({ analyse, typeDeclare }: { analyse: AnalysePhoto; typeDeclare: string }) {
  const { t } = useI18n();
  const r = analyse.resultat!;
  const croisement = analyse.croisement;
  const elements = elementsTries(r);
  const nomElement = (code: string) => libelle(t, `ap.el.${code}`, code);
  const danger = r.personnes_en_danger === "oui";

  return (
    <>
      {/* En premier : l'écart avec le type déclaré, puis les éléments vus, le passage et les personnes en danger. */}
      {croisement?.type.accord === "ecart" && (
        <p className="pro-banner tone-warning is-compact analyse-photo__ecart" role="note">
          <strong>
            {t("ap.ecart", {
              type: typeDeclare,
              elements: croisement.type.elements_autres.map(nomElement).join(", "),
            })}
          </strong>
        </p>
      )}
      <h4 className="analyse-photo__h4">{t("ap.elementsVus")}</h4>
      {elements.length ? (
        <ul className="analyse-photo__elements">
          {elements.map((e) => (
            <li key={e.element} className={`analyse-photo__element is-${e.confiance}`}>
              <strong>{nomElement(e.element)}</strong> <span>{t(`ap.conf.${e.confiance}`)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="analyse-photo__vide">{t("ap.aucunElement")}</p>
      )}
      <Dl
        items={[
          [t("ap.passage"), t(`ap.passage.${r.passage}`)],
          [
            t("ap.personnesDanger"),
            <span key="danger" className={danger ? "analyse-photo__danger" : undefined}>
              {t(`ap.${r.personnes_en_danger}`)}
            </span>,
          ],
        ]}
      />
      {croisement && <Cause analyse={analyse} typeDeclare={typeDeclare} />}

      <details className="pro-plus">
        <summary>{t("ap.plus")}</summary>
        <Dl
          items={[
            [t("ap.personnesVisibles"), t(`ap.${r.personnes_visibles}`)],
            [t("ap.degats"), t(`ap.degats.${r.degats_visibles}`)],
            [t("ap.qualite"), t(`ap.qualite.${r.qualite}`)],
            [t("ap.description"), <span key="desc" dir="auto">{r.description}</span>],
          ]}
        />
        <p className="pro-sources">{t("ap.personnesNote")}</p>
        {r.hors_sujet && <p className="pro-sources">{t("ap.horsSujet")}</p>}
        {analyse.modele && (
          <p className="pro-sources">
            {t("ap.modele", {
              m: analyse.modele,
              s: Math.round((analyse.duree_ms ?? 0) / 100) / 10,
              n: analyse.essais,
            })}
          </p>
        )}
      </details>
    </>
  );
}

function Cause({ analyse, typeDeclare }: { analyse: AnalysePhoto; typeDeclare: string }) {
  const { t } = useI18n();
  const croisement = analyse.croisement!;
  const accord = croisement.type.accord;
  const cause = croisement.cause;
  return (
    <div className="analyse-photo__croisement">
      {accord === "accord" && <p>{t("ap.accord", { type: typeDeclare })}</p>}
      {accord === "rien_de_visible" && <p>{t("ap.rienDeVisible", { type: typeDeclare })}</p>}
      {accord === "non_comparable" && <p>{t("ap.nonComparable")}</p>}
      <p>
        {cause
          ? t("ap.cause", {
              type: libelle(t, `zr.type.${cause.type_code}`, cause.type_code),
              source: cause.source === "plan" ? t("ap.cause.plan") : t("ap.cause.signalements", { n: cause.nombre }),
            })
          : t("ap.causeInconnue")}
      </p>
    </div>
  );
}

function AvisPco({ analyse, onEnregistre }: { analyse: AnalysePhoto; onEnregistre: (a: AnalysePhoto) => void }) {
  const { t } = useI18n();
  const { notify } = useToast();
  const actuel = analyse.avis;
  const [ouvert, setOuvert] = useState(!actuel);
  const [avis, setAvis] = useState<AvisCode | null>(actuel?.avis ?? null);
  const [motif, setMotif] = useState<string | null>(actuel?.motif ?? null);
  const [precision, setPrecision] = useState(actuel?.precision ?? "");
  const [pending, setPending] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  if (!analyse.peut_donner_avis || !ouvert) {
    return (
      <div className="analyse-photo__avis">
        {actuel && <p>{t("ap.avis.actuel", { avis: t(`ap.avis.${actuel.avis}`) })}</p>}
        {analyse.peut_donner_avis && (
          <button type="button" className="rc-btn rc-btn--soft" onClick={() => setOuvert(true)}>
            {t("ap.avis.modifier")}
          </button>
        )}
      </div>
    );
  }

  function enregistrer() {
    const erreur = erreurAvis(avis, motif, precision);
    if (erreur || !avis) {
      setErr(t(erreur ?? "ap.avis.choisir"));
      return;
    }
    setPending(true);
    setErr(null);
    analysePhotoActions
      .avis(analyse.signalement_id, avis, avis === "juste" && !motif ? null : motif, precision)
      .then((a) => {
        onEnregistre(a);
        setOuvert(false);
        notify(t("ap.avis.enregistre"));
      })
      .catch((e: unknown) => setErr(errorMessage(e)))
      .finally(() => setPending(false));
  }

  return (
    <div className="analyse-photo__avis pro-form">
      <h4 className="analyse-photo__h4">{t("ap.avis.titre")}</h4>
      <p className="pro-sources">{t("ap.avis.aide")}</p>
      <div className="analyse-photo__choix" role="group" aria-label={t("ap.avis.titre")}>
        {AVIS.map((code) => (
          <button
            key={code}
            type="button"
            className={`rc-btn ${avis === code ? "rc-btn--primary" : "rc-btn--soft"}`}
            aria-pressed={avis === code}
            onClick={() => setAvis(code)}
          >
            {t(`ap.avis.${code}`)}
          </button>
        ))}
      </div>
      {avis && avis !== "juste" && (
        <Field label={t("ap.avis.motif")} wide>
          <select className="pro-input" value={motif ?? ""} onChange={(e) => setMotif(e.target.value || null)}>
            <option value="">{t("ap.avis.choisirMotif")}</option>
            {MOTIFS_AVIS.map((code) => (
              <option key={code} value={code}>
                {t(`ap.motif.${code}`)}
              </option>
            ))}
          </select>
        </Field>
      )}
      {avis && (
        <Field label={t("ap.avis.precision")} wide>
          <TexteDictable value={precision} onChange={setPrecision} maxLength={PRECISION_MAX} rows={2} />
        </Field>
      )}
      {err && <p className="pro-banner tone-danger is-compact">{err}</p>}
      <button type="button" className="rc-btn rc-btn--primary" disabled={pending} onClick={enregistrer}>
        {t("ap.avis.enregistrer")}
      </button>
    </div>
  );
}
