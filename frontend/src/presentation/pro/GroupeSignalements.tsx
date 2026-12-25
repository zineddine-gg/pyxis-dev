// 25/12 : signalements d'une même catastrophe réunis sur une alerte (signalements/groupes.py). L'application les
// réunit seule ; le PCO de la Protection civile corrige : il sort un signalement, ou en réunit deux.

import { useState } from "react";
import { useI18n } from "../../application/i18n";
import { signalementActions, useGroupe, usePhotoUrl } from "../../application/signalements";
import { announce } from "../../application/live";
import { errorMessage } from "../../application/useAsync";
import type { AlerteModule, MembreGroupe, NatureRejet } from "../../domain/signalement";
import { MAP_COLORS } from "../couleurs";
import PhrasesRapides from "../components/PhrasesRapides";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { Drawer, Field, ProMap, type MapPoint } from "./ui";
import { useToast } from "./useToast";
import "./groupeSignalements.css";

const VISIBLES = 3;

/** Type d'événement dans la langue de l'écran (celui du serveur s'il est inconnu). */
function useTypeEvenement() {
  const { t } = useI18n();
  return (code: string, libelle: string) => {
    const texte = t(`s7.evt.${code}`);
    return texte === `s7.evt.${code}` ? libelle : texte;
  };
}

/** Sur la carte de la liste : combien de signalements, et la question quand une autre alerte lui ressemble. */
export function ResumeGroupe({ s }: { s: AlerteModule }) {
  const { t } = useI18n();
  // Déjà sorti par le PCO : la question ne lui est pas reposée ici, seulement dans le détail (retour en arrière).
  const proposition = s.groupe.propositions.find((p) => p.raison !== "deja_sorti");
  if (s.groupe.total < 2 && !proposition) return null;
  return (
    <p className="rg-ligne">
      {s.groupe.total > 1 && <strong>{t("rg.total", { n: s.groupe.total, a: s.groupe.auteurs })}</strong>}
      {s.groupe.total > 1 && s.groupe.photos > 0 && <span>{t("rg.photos", { n: s.groupe.photos })}</span>}
      {proposition && <span className="rg-question">{t("rg.badge", { ref: proposition.reference })}</span>}
    </p>
  );
}

/** Dans le tiroir : les alertes qui ressemblent à celle-ci ; un clic les réunit. */
export function PropositionsGroupe({ s, onReuni }: { s: AlerteModule; onReuni: (id: number) => void }) {
  const { t } = useI18n();
  const { notify } = useToast();
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  if (!s.groupe.propositions.length) return null;

  async function reunir(id: number, reference: string) {
    setErreur(null);
    setPending(true);
    try {
      await signalementActions.rattacher(s.id, id);
      notify(t("rg.prop.fait", { ref: s.reference, cible: reference }));
      onReuni(id);
    } catch (e) {
      setErreur(errorMessage(e));
      setPending(false);
    }
  }

  return (
    <section>
      <h3 className="op-h3">{t(s.groupe.propositions.every((p) => p.raison === "deja_sorti") ? "rg.prop.titreSorti" : "rg.prop.titre")}</h3>
      <ul className="rg-liste">
        {s.groupe.propositions.map((p) => (
          <li key={p.id}>
            <div className="rg-liste__texte">
              <strong>
                {p.reference} · {p.categorie_libelle}
              </strong>
              <span className="pro-sub">
                {[
                  t(`rg.prop.${p.raison}`),
                  p.distance_m !== null ? t("rg.prop.distance", { n: p.distance_m }) : null,
                  t("rg.prop.total", { n: p.total }),
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
            </div>
            <button type="button" className="rc-btn rc-btn--soft rc-btn--small" disabled={pending} onClick={() => void reunir(p.id, p.reference)}>
              {t("rg.prop.oui")}
            </button>
          </li>
        ))}
      </ul>
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
    </section>
  );
}

function PhotoMembre({ m }: { m: MembreGroupe }) {
  const { t } = useI18n();
  const url = usePhotoUrl(m.id, m.a_photo);
  const [grande, setGrande] = useState(false);
  if (!url) return null;
  return (
    <button
      type="button"
      className={`rg-liste__photo${grande ? " is-grande" : ""}`}
      aria-expanded={grande}
      aria-label={t("rg.photo", { ref: m.reference })}
      onClick={() => setGrande((v) => !v)}
    >
      <img src={url} alt="" />
    </button>
  );
}

/** Le premier reçu, puis les plus récents : ceux que le PCO n'a pas encore lus sont en haut. */
function recentsDabord(recus: MembreGroupe[] = []): MembreGroupe[] {
  return [...recus.filter((m) => m.principal), ...recus.filter((m) => !m.principal).reverse()];
}

/** Dans le tiroir : carte et liste des signalements réunis ; le PCO de la Protection civile peut en sortir un. */
export function SignalementsReunis({ s, peutSortir }: { s: AlerteModule; peutSortir: boolean }) {
  const { t, lang } = useI18n();
  const type = useTypeEvenement();
  const { notify } = useToast();
  const { data, error } = useGroupe(s.id, s.groupe.version);
  const [tous, setTous] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function sortir(m: MembreGroupe) {
    setErreur(null);
    setPending(true);
    try {
      await signalementActions.detacher(m.id);
      notify(t("rg.sorti", { ref: m.reference }));
    } catch (e) {
      setErreur(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  const lignes = recentsDabord(data?.signalements);
  const affichees = tous ? lignes : lignes.slice(0, VISIBLES);
  const points: MapPoint[] = lignes
    .filter((m) => m.latitude !== null && m.longitude !== null)
    .map((m) => ({
      id: String(m.id),
      pos: [m.latitude as number, m.longitude as number],
      color: m.principal ? MAP_COLORS.danger : MAP_COLORS.warning,
      label: m.reference,
      sub: m.auteur.nom_complet,
    }));

  return (
    <section>
      <h3 className="op-h3">{t("rg.titre", { n: s.groupe.total })}</h3>
      {peutSortir && <p className="pro-sub">{t("rg.aide")}</p>}
      {error && <p className="pro-banner tone-danger is-compact">{error}</p>}
      {points.length > 0 && <ProMap points={points} height={200} center={points[0].pos} zoom={13} fit />}
      <ul className="rg-liste">
        {affichees.map((m) => (
          <li key={m.id}>
            <PhotoMembre m={m} />
            <div className="rg-liste__texte">
              <strong>
                {m.reference}
                {m.principal && ` · ${t("rg.premier")}`}
              </strong>
              <span className="pro-sub">
                <bdi>{formatDateTime(m.signale_le ?? m.cree_le, lang)}</bdi> · <bdi>{m.auteur.nom_complet}</bdi>
              </span>
              {m.categorie !== s.categorie && <span>{t("rg.dit", { type: type(m.categorie, m.categorie_libelle) })}</span>}
              <p dir="auto">{m.description || t("rg.sansTexte")}</p>
              {m.nombre_personnes > 0 && <span className="pro-sub">{t("rg.personnes", { n: m.nombre_personnes })}</span>}
              {m.nature_rejet && <span className="pro-sub">{t(`rg.rejet.${m.nature_rejet}`)}</span>}
            </div>
            {/* Une fois l'alerte confirmée, les interventions sont liées au premier signalement : il ne se sort plus. */}
            {peutSortir && (!m.principal || s.statut === "non_verifie") && (
              <button
                type="button"
                className="rc-btn rc-btn--soft rc-btn--small"
                disabled={pending}
                aria-label={t("rg.sortirAria", { ref: m.reference })}
                onClick={() => void sortir(m)}
              >
                {t("rg.sortir")}
              </button>
            )}
          </li>
        ))}
      </ul>
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
      {tous && data && data.total > lignes.length && <p className="pro-sub">{t("rg.limite", { n: lignes.length })}</p>}
      {lignes.length > VISIBLES && (
        <button type="button" className="rc-btn rc-btn--soft rc-btn--small" onClick={() => setTous((v) => !v)}>
          {tous ? t("rg.voirMoins") : t("rg.voirTous", { n: lignes.length })}
        </button>
      )}
    </section>
  );
}

/** Lesquels sont volontaires, quand plusieurs personnes ont signalé la même fausse catastrophe. */
function ChoixVolontaires({ s, coches, onChange }: { s: AlerteModule; coches: number[]; onChange: (ids: number[]) => void }) {
  const { t, lang } = useI18n();
  const { data, error } = useGroupe(s.id, s.groupe.version);
  return (
    // Pas un <label> autour de la liste : un clic à côté d'une ligne cocherait le premier signalement.
    <fieldset className="pro-fieldset is-wide">
      <legend>{t("rg.rejet.lesquels")}</legend>
      {error && <p className="pro-banner tone-danger is-compact">{error}</p>}
      <ul className="rg-cocher">
        {recentsDabord(data?.signalements).map((m) => (
          <li key={m.id}>
            <label className="pro-check">
              <input
                type="checkbox"
                checked={coches.includes(m.id)}
                onChange={(e) => onChange(e.target.checked ? [...coches, m.id] : coches.filter((x) => x !== m.id))}
              />
              <span>
                {/* bdi : en arabe, la date, le nom et la référence ne se mélangent pas. */}
                <bdi>{m.reference}</bdi> · <bdi>{m.auteur.nom_complet}</bdi> · <bdi>{formatDateTime(m.signale_le ?? m.cree_le, lang)}</bdi>
              </span>
            </label>
          </li>
        ))}
      </ul>
      {data && data.total > data.signalements.length && <p className="pro-sub">{t("rg.limite", { n: data.signalements.length })}</p>}
    </fieldset>
  );
}

const NATURES: NatureRejet[] = ["bonne_foi", "volontaire"];

/** Fausse alerte : motif, et erreur de bonne foi ou fausse alerte volontaire. Rien n'est choisi d'avance. `s` doit
 * rester à jour pendant la saisie : un signalement qui arrive entre-temps se lit avant de rejeter. */
export function RejetDialog({ s, motifInitial = "", onClose }: { s: AlerteModule; motifInitial?: string; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [nature, setNature] = useState<NatureRejet | null>(null);
  const [coches, setCoches] = useState<number[]>([]);
  const [motif, setMotif] = useState(motifInitial);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [vue, setVue] = useState(s.groupe.version);
  const plusieurs = s.groupe.total > 1;
  const aLire = s.groupe.version !== vue;

  async function rejeter() {
    const manque =
      aLire ? t("rg.rejet.nouveaux")
      : !s.exercice && nature === null ? t("rg.rejet.choisir")
      : nature === "volontaire" && plusieurs && !coches.length ? t("rg.rejet.cocher")
      : motif.trim().length < 5 ? t("s3.motifMin", { min: 5 })
      : null;
    setErreur(manque);
    if (manque) return;
    setPending(true);
    try {
      await signalementActions.rejeter(s.id, motif.trim(), nature, nature === "volontaire" && coches.length ? coches : undefined, vue);
      notify(t("s2a.al.rejete", { ref: s.reference }));
      onClose();
    } catch (e) {
      setErreur(errorMessage(e));
      setPending(false);
      announce(null); // refusé parce que l'alerte a changé : elle se recharge, et la fenêtre montre ce qui est nouveau
    }
  }

  return (
    <Drawer
      title={t("s10p.rejeterTitre", { ref: s.reference })}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>
            {t("s3.cancel")}
          </button>
          <button type="button" className={btn(space, "danger")} disabled={pending || aLire} onClick={() => void rejeter()}>
            {pending ? t("sp.sending") : t("s2a.al.fausseAlerte")}
          </button>
        </div>
      }
    >
      <div className="pro-form">
        {aLire ? (
          <div className="rg-nouveaux is-wide">
            <p className="pro-banner tone-warning is-compact" role="alert">{t("rg.rejet.nouveaux")}</p>
            {plusieurs && <SignalementsReunis s={s} peutSortir />}
            <button
              type="button"
              className="rc-btn rc-btn--soft rc-btn--small"
              onClick={() => {
                setVue(s.groupe.version);
                setNature(null); // la réponse valait pour l'alerte d'avant
                setCoches([]);
                setErreur(null);
              }}
            >
              {t("rg.rejet.lu")}
            </button>
          </div>
        ) : (
          plusieurs && <p className="pro-banner tone-warning is-compact is-wide">{t("rg.rejet.tous", { n: s.groupe.total })}</p>
        )}
        {!s.exercice && (
          <fieldset className="pro-fieldset is-wide">
            <legend>{t("rg.rejet.nature")}</legend>
            <div className="rg-choix">
              {NATURES.map((n) => (
                <label key={n} className={nature === n ? "is-active" : ""}>
                  <input type="radio" name="nature-rejet" checked={nature === n} onChange={() => setNature(n)} />
                  <span>
                    <strong>{t(`rg.rejet.${n}`)}</strong>
                    <small className="pro-sub">{t(`rg.rejet.${n}.aide`)}</small>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
        )}
        {nature === "volontaire" && plusieurs && !aLire && <ChoixVolontaires s={s} coches={coches} onChange={setCoches} />}
        <Field label={t("s2a.al.motif")} hint={t("s10p.rejeterAide")} wide>
          <PhrasesRapides groupe="motifAlerte" value={motif} onChange={setMotif} maxLength={1000} />
          <TexteDictable rows={3} maxLength={1000} value={motif} onChange={setMotif} />
        </Field>
        {erreur && (
          <p className="pro-banner tone-danger is-compact is-wide" role="alert">
            {erreur}
          </p>
        )}
      </div>
    </Drawer>
  );
}
