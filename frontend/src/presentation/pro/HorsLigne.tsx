// Écrans sans réseau (BF22) : bandeau « hors ligne » avec l'heure des données, envois en attente et refusés (avec le
// motif du serveur), numéros utiles pour appeler quand rien ne part. D'abord pour l'agent ; suite 12, tâche 95 : pour
// tous les comptes (le bandeau et la liste des envois sont aussi posés dans la coque commune, `HorsLigneGlobal`).

import { useEffect, useSyncExternalStore } from "react";
import { useAuth } from "../../application/auth/useAuth";
import { useJoignable, useFileEnvois, type Envoi } from "../../application/horsLigne";
import { useI18n } from "../../application/i18n";
import { LECTURE_GARDEE, reseau } from "../../data/http";
import type { Tache } from "../../domain/orsec";
import { formatDateTime } from "../format";
import "./HorsLigneGlobal.css";

function heure(iso: string, lang: string): string {
  return new Intl.DateTimeFormat(lang === "ar" ? "ar-DZ" : "fr-FR", { hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
}

/* Bandeau et liste posés par une page (écrans de l'agent) : la coque commune ne les répète pas. */
const POSES = "cadm:hl-poses";
const poses = { bandeau: 0, envois: 0 };

function usePose(quoi: keyof typeof poses): void {
  useEffect(() => {
    poses[quoi] += 1;
    window.dispatchEvent(new Event(POSES));
    return () => {
      poses[quoi] -= 1;
      window.dispatchEvent(new Event(POSES));
    };
  }, [quoi]);
}

function abonner(evenement: string) {
  return (rappel: () => void) => {
    window.addEventListener(evenement, rappel);
    return () => window.removeEventListener(evenement, rappel);
  };
}
const abonnerPoses = abonner(POSES);
const abonnerLectures = abonner(LECTURE_GARDEE);

/** Bandeau affiché tant que le serveur ne répond pas : le compte voit de quand datent les données. */
export function BandeauHorsLigne({ majLe, horsLigne }: { majLe: string | null; horsLigne: boolean }) {
  usePose("bandeau");
  return <Bandeau majLe={majLe} horsLigne={horsLigne} />;
}

function Bandeau({ majLe, horsLigne }: { majLe: string | null; horsLigne: boolean }) {
  const { t, lang } = useI18n();
  const { user } = useAuth();
  // Comptes qui prennent des décisions pour la population ou le plan : elles ne sont jamais gardées pour plus tard.
  const decideur = !!user && !["citoyen", "agent_module", "sans_role"].includes(user.role_code);
  const joignable = useJoignable();
  const { envois } = useFileEnvois();
  const attente = envois.filter((e) => e.statut === "en_attente").length;
  if (joignable && !horsLigne) return null;
  // Suite 12, tâche 95 : tous les comptes gardent leurs données et leurs actions de suivi (plus seulement l'agent).
  return (
    <p className="pro-banner tone-warning is-compact hl-bandeau" role="status">
      <strong>{t("hl.horsLigne")}</strong>
      <span>
        {majLe ? t("hl.donneesDu", { date: formatDateTime(majLe, lang) }) : t("hl.aucuneDonnee")} {t("hl.actionsGardees")}
        {attente > 0 && ` ${t("hl.enAttenteN", { n: attente })}`}
        {decideur && ` ${t("hlt.decisions")}`}
      </span>
    </p>
  );
}

/** Ce que l'écran montre d'une action en file : son texte (clé traduite pour les actions de la tâche 95). */
function useLibelle(): (e: Envoi) => string {
  const { t } = useI18n();
  return (e) => (e.type === "requete" ? t(e.libelle) : e.libelle);
}

/** Actions faites sans réseau : en attente d'envoi, ou refusées par le serveur avec leur motif. */
export function EnvoisEnAttente() {
  usePose("envois");
  return <ListeEnvois />;
}

function ListeEnvois() {
  const { t, lang } = useI18n();
  const { user } = useAuth();
  const libelle = useLibelle();
  const joignable = useJoignable();
  const { envois, retirer, reessayer } = useFileEnvois();
  if (envois.length === 0) return null;
  const attente = envois.filter((e) => e.statut === "en_attente");
  const refuses = envois.filter((e) => e.statut === "refuse");
  return (
    <section className="hl-envois" aria-label={t("hl.envois")}>
      {attente.length > 0 && (
        <div className="hl-bloc">
          <div className="hl-bloc__tete">
            <h2 className="op-h2">
              {t("hl.attenteTitre", { n: attente.length })}
            </h2>
            {joignable && (
              <button type="button" className="rc-btn rc-btn--soft" onClick={reessayer}>
                {t("hl.envoyerMaintenant")}
              </button>
            )}
          </div>
          <ol className="hl-liste">
            {attente.map((e) => (
              <li key={e.action_id}>
                <span className="hl-heure">{heure(e.fait_le, lang)}</span> {libelle(e)}
              </li>
            ))}
          </ol>
        </div>
      )}
      {refuses.length > 0 && (
        <div className="hl-bloc is-refus">
          <h2 className="op-h2">{t("hl.refuses")}</h2>
          <ul className="hl-liste">
            {refuses.map((e) => (
              <li key={e.action_id}>
                <span>
                  <span className="hl-heure">{heure(e.fait_le, lang)}</span> {libelle(e)}
                  <br />
                  <strong>{e.motif}</strong>
                </span>
                <button type="button" className="rc-btn rc-btn--soft" onClick={() => retirer(e.action_id)}>
                  {t("hl.compris")}
                </button>
              </li>
            ))}
          </ul>
          <p className="pro-sub">{t(user?.role_code === "agent_module" ? "hl.prevenezPco" : "hlt.refaire")}</p>
        </div>
      )}
    </section>
  );
}

// Le nom de chaque service est une clé i18n ; les numéros n'ont pas changé.
const URGENCES = [
  { nom: "hl.protectionCivile", tel: "14" },
  { nom: "hl.police", tel: "17" },
  { nom: "hl.gendarmerie", tel: "1055" },
];

/** Numéros utiles, consultables sans réseau : les PCO de ses tâches, puis les numéros d'urgence. */
export function NumerosUtiles({ taches }: { taches: Tache[] }) {
  const { t: tr } = useI18n();
  const pco = new Map(taches.filter((t) => t.responsable.telephone).map((t) => [t.responsable.id, t.responsable]));
  return (
    <section className="op-section hl-numeros" aria-labelledby="hl-numeros">
      <h2 className="op-h2" id="hl-numeros">{tr("hl.numeros")}</h2>
      <ul className="hl-liste">
        {[...pco.values()].map((r) => (
          <li key={r.id}>
            <span>{tr("hl.votrePco", { nom: r.nom_complet })}</span>
            <a className="rc-btn rc-btn--soft hl-appel" dir="ltr" href={`tel:${r.telephone}`}>{r.telephone}</a>
          </li>
        ))}
        {URGENCES.map((u) => (
          <li key={u.tel}>
            <span>{tr(u.nom)}</span>
            <a className="rc-btn rc-btn--soft hl-appel" dir="ltr" href={`tel:${u.tel}`}>{u.tel}</a>
          </li>
        ))}
      </ul>
    </section>
  );
}

/**
 * Suite 12, tâche 95 : bandeau « Hors ligne » et envois en attente de TOUS les comptes, posés une fois dans la coque
 * commune (citoyen, professionnel, administrateur). Une page qui pose déjà les siens (écrans de l'agent) n'en a pas
 * deux. Le citoyen voit aussi les numéros d'urgence, qu'il peut appeler sans réseau de données.
 */
export function HorsLigneGlobal() {
  const { t: tr } = useI18n();
  const { user } = useAuth();
  const joignable = useJoignable();
  const { envois } = useFileEnvois();
  const posesPage = useSyncExternalStore(abonnerPoses, () => `${poses.bandeau}:${poses.envois}`, () => "0:0");
  const donneesDu = useSyncExternalStore(abonnerLectures, reseau.donneesDu, () => null);
  if (!user) return null;
  const [bandeauPage, envoisPage] = posesPage.split(":").map((n) => Number(n) > 0);
  return (
    <div className="hlg">
      {!bandeauPage && !joignable && <Bandeau majLe={donneesDu} horsLigne />}
      {!joignable && user.role_code === "citoyen" && (
        <p className="hl-urgences" role="note">
          <span>{tr("hlt.urgences")}</span>
          {URGENCES.map((u) => (
            <a key={u.tel} className="rc-btn rc-btn--soft hl-appel" dir="ltr" href={`tel:${u.tel}`} aria-label={`${tr(u.nom)} ${u.tel}`}>
              {u.tel}
            </a>
          ))}
        </p>
      )}
      {!envoisPage && envois.length > 0 && <ListeEnvois />}
    </div>
  );
}
