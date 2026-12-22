// L5 : suivi des 4 mesures de relèvement (décret 19-59, art. 18 ; loi 24-04, art. 80) : services essentiels, retour des
// sinistrés à une vie normale, reprise des activités économiques, soutien psychologique et santé. Chaque module concerné
// indique l'état de sa mesure (non commencée, en cours, faite) et un commentaire dicté ; l'autorité lit l'ensemble sur
// la console du plan. Le suivi figure au rapport de levée. Le PCF ou le PCO du module modifie sa ligne pendant la phase
// de relèvement ; un module en attente ne déclare rien « en cours » ni « faite » (le serveur vérifie ses droits).

import { useState } from "react";
import { useI18n } from "../../application/i18n";
import { announce, useLiveAsync, useRafraichissement } from "../../application/live";
import { errorMessage } from "../../application/useAsync";
import { releveApi } from "../../data/sprint3Api";
import type { EtatMesureReleve, MesureReleve, SuiviModuleReleve } from "../../domain/redaction";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { useToast } from "./useToast";
import { Badge, Chips, Field, type Tone } from "./ui";

const ETATS: EtatMesureReleve[] = ["non_commence", "en_cours", "fait"];
const TON: Record<EtatMesureReleve, Tone> = { non_commence: "neutral", en_cours: "warning", fait: "success" };

/** Suivi des mesures de relèvement d'un plan. `module` : n'afficher que les lignes de ce module (écran du PCF).
 * `enHaut` (suite 7, tâche 54) : bloc « Mesures du relèvement » placé en haut de la page, toujours ouvert ; pour le
 * PCF, chaque ligne montre l'état et un bouton « Remplir » qui ouvre la saisie. */
export function SuiviReleveMesures({ planId, module, enHaut = false, titrePlan }: { planId: number; module?: number; enHaut?: boolean; titrePlan?: string }) {
  const { t } = useI18n();
  // Module engagé, mesure confiée ou remplie depuis un autre compte : le bloc suit, sans quitter la page.
  const suivi = useLiveAsync(() => releveApi.lire(planId), [planId]);
  useRafraichissement(suivi.data?.actif === true && suivi.data.en_releve, suivi.reload);
  if (suivi.error && !suivi.data) return <p className="pro-banner tone-danger is-compact">{suivi.error}</p>;
  if (!suivi.data) return null;
  const mesures = suivi.data.mesures
    .map((m) => ({ ...m, modules: module ? m.modules.filter((l) => l.numero === module) : m.modules }))
    // Suite 13, tâche 104 : une mesure sans module reste affichée (« non attribuée »), sauf sur l'écran d'un seul module.
    .filter((m) => m.modules.length > 0 || module === undefined);
  if (!suivi.data.en_releve || mesures.length === 0) return null;
  const faits = mesures.reduce((n, m) => n + m.modules.filter((l) => l.etat === "fait").length, 0);
  // Vue d'ensemble : une mesure que personne ne suit compte aussi (sinon « 3 sur 3 » alors qu'il en manque une).
  const total = mesures.reduce((n, m) => n + (m.modules.length || (module === undefined ? 1 : 0)), 0);

  return (
    <details
      className={enHaut ? "pro-plus releve-haut" : "pro-plus"}
      open={enHaut || mesures.some((m) => m.modules.some((l) => l.peut_modifier))}
      aria-label={enHaut ? t("s7.mr.titre", { faits, total }) : undefined}
    >
      <summary>
        {enHaut ? t("s7.mr.titre", { faits, total }) : t("l5.releve.title", { faits, total })}
        {enHaut && titrePlan && <span className="pro-sub"> · {titrePlan}</span>}
      </summary>
      <p className="pro-sub">{t("l5.releve.lead")}</p>
      {mesures.map((m) => (
        <Mesure
          key={m.code}
          planId={planId}
          mesure={m}
          designation={module === undefined}
          actif={suivi.data!.actif}
          compact={enHaut && module !== undefined}
          onSaved={(data) => suivi.setData(() => data)}
        />
      ))}
    </details>
  );
}

function Mesure({
  planId, mesure, designation, actif, compact, onSaved,
}: {
  planId: number;
  mesure: MesureReleve;
  designation: boolean;
  actif: boolean;
  compact: boolean;
  onSaved: (data: Awaited<ReturnType<typeof releveApi.lire>>) => void;
}) {
  const { t } = useI18n();
  return (
    <section>
      <h3 className="op-h3">
        {t(`l5.releve.mesure.${mesure.code}`)}{" "}
        {!mesure.attribuee && <Badge tone="danger">{t("s13.mr.nonAttribuee")}</Badge>}
      </h3>
      {!mesure.attribuee && <p className="pro-sub">{t("s13.mr.explication")}</p>}
      <ul className="pro-list">
        {mesure.modules.map((l) => (
          <LigneModule key={l.numero} planId={planId} code={mesure.code} ligne={l} actif={actif} compact={compact} onSaved={onSaved} />
        ))}
      </ul>
      {designation && mesure.peut_designer && mesure.candidats.length > 0 && (
        <DesignerModule planId={planId} mesure={mesure} onSaved={onSaved} />
      )}
    </section>
  );
}

/** Suite 13, tâche 104 : l'autorité choisit, parmi les modules déjà mobilisés, celui qui suit la mesure. */
function DesignerModule({ planId, mesure, onSaved }: {
  planId: number;
  mesure: MesureReleve;
  onSaved: (data: Awaited<ReturnType<typeof releveApi.lire>>) => void;
}) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const [module, setModule] = useState("");
  const [pending, setPending] = useState(false);

  async function designer() {
    setPending(true);
    try {
      onSaved(announce(await releveApi.designer(planId, mesure.code, Number(module))));
      notify(t("s13.mr.fait"));
      setModule("");
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  const formulaire = (
    <div className="s3-start">
      <Field label={t("s13.mr.choisir")} hint={t("s13.mr.choisirAide")}>
        <select className="pro-input" value={module} onChange={(e) => setModule(e.target.value)}>
          <option value="">{t("s13.mr.choisirVide")}</option>
          {mesure.candidats.map((c) => (
            <option key={c.numero} value={c.numero}>M{c.numero} · {lang === "ar" && c.nom_arabe ? c.nom_arabe : c.nom}</option>
          ))}
        </select>
      </Field>
      <button type="button" className={btn(space, "primary", true)} disabled={pending || !module} onClick={() => void designer()}>
        {t("s13.mr.designer")}
      </button>
    </div>
  );
  // Une fois un module désigné, le choix se replie.
  return mesure.attribuee ? (
    <details className="pro-plus">
      <summary>{t("s13.mr.changer")}</summary>
      {formulaire}
    </details>
  ) : formulaire;
}

function LigneModule({
  planId, code, ligne, actif, compact, onSaved,
}: {
  planId: number;
  code: string;
  ligne: SuiviModuleReleve;
  actif: boolean;
  compact: boolean;
  onSaved: (data: Awaited<ReturnType<typeof releveApi.lire>>) => void;
}) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const [etat, setEtat] = useState<EtatMesureReleve>(ligne.etat);
  const [commentaire, setCommentaire] = useState(ligne.commentaire ?? "");
  const [pending, setPending] = useState(false);
  // Le PCF et le PCO remplissent la même ligne : si l'autre l'a changée, la saisie non commencée suit ; une saisie en
  // cours est gardée et le texte enregistré est montré, pour ne pas l'effacer sans le voir.
  const [lue, setLue] = useState(ligne);
  const [entretemps, setEntretemps] = useState(false);
  if (ligne.maj_le !== lue.maj_le) {
    const commencee = etat !== lue.etat || commentaire.trim() !== (lue.commentaire ?? "");
    const pareille = etat === ligne.etat && commentaire.trim() === (ligne.commentaire ?? "");
    setLue(ligne);
    setEntretemps(commencee && !pareille);
    if (!commencee) {
      setEtat(ligne.etat);
      setCommentaire(ligne.commentaire ?? "");
    }
  }
  // En haut de la page du PCF : la saisie reste fermée tant qu'il ne clique pas sur « Remplir ».
  const [saisie, setSaisie] = useState(!compact);
  const modifiable = actif && ligne.peut_modifier;
  const etats = ligne.peut_avancer ? ETATS : ETATS.filter((e) => e === "non_commence");
  const change = etat !== ligne.etat || commentaire.trim() !== (ligne.commentaire ?? "");

  async function enregistrer() {
    setPending(true);
    try {
      onSaved(announce(await releveApi.modifier(planId, code, etat, commentaire.trim())));
      notify(t("l5.releve.saved"));
      if (compact) setSaisie(false);
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <li>
      <strong>M{ligne.numero} · {lang === "ar" && ligne.nom_arabe ? ligne.nom_arabe : ligne.nom}</strong>{" "}
      {ligne.designe && <span className="pro-sub">({t("s13.mr.designe")}) </span>}
      {!ligne.mobilise && <span className="pro-sub">({t("l5.releve.libere")}) </span>}
      <Badge tone={TON[ligne.etat]}>{t(`l5.releve.etat.${ligne.etat}`)}</Badge>
      {ligne.maj_le && <span className="pro-sub"> · {t("l5.releve.majLe", { date: formatDateTime(ligne.maj_le, lang) })}</span>}
      {modifiable && saisie && entretemps && <p className="pro-banner tone-warning is-compact">{t("l5.releve.entretemps")}</p>}
      {(!modifiable || !saisie || entretemps) && ligne.commentaire && <p className="pro-sub">{ligne.commentaire}</p>}
      {modifiable && !saisie && (
        <button type="button" className={btn(space, "primary", true)} aria-expanded={false} onClick={() => setSaisie(true)}>
          {t("s7.mr.remplir")}
        </button>
      )}
      {modifiable && saisie && (
        <div>
          <Chips<EtatMesureReleve>
            label={t("l5.releve.etatLabel")}
            value={etat}
            onChange={setEtat}
            options={etats.map((e) => ({ value: e, label: t(`l5.releve.etat.${e}`) }))}
          />
          {!ligne.peut_avancer && <p className="pro-sub">{t("l5.releve.attente")}</p>}
          <TexteDictable
            value={commentaire}
            onChange={setCommentaire}
            maxLength={1000}
            rows={2}
            placeholder={t("l5.releve.commentaire")}
            aria-label={t("l5.releve.commentaire")}
          />
          <button type="button" className={btn(space, "primary", true)} disabled={pending || !change} onClick={() => void enregistrer()}>
            {t("l5.releve.save")}
          </button>
        </div>
      )}
    </li>
  );
}
