// Zones surveillées (OC-12 C3, D29) : carte d'une zone colorée selon son état, missions de surveillance des agents.
// - le PCO de la Protection civile ou du module 2 du territoire envoie des agents disponibles de son module avec une
//   mission prédéfinie et une consigne dictée (`EnvoyerAgents`) ;
// - le PCO et le PCF suivent les missions de leur module (`MissionsZoneVue`) ;
// - l'agent voit ses missions dans « Mes tâches » avec la carte de la zone, les passe en cours puis faites et envoie
//   ses comptes rendus : constat prédéfini et précision dictée (`MesMissionsZone`).
// Les droits sont vérifiés par le serveur ; l'écran n'affiche que ce qu'il permet.

import { useState, type FormEvent } from "react";
import { useI18n } from "../../application/i18n";
import { surveillanceActions, useAgentsMission, useMesMissionsZone, useMissionsZone } from "../../application/surveillance";
import { errorMessage } from "../../application/useAsync";
import {
  AGENTS_PAR_ENVOI_MAX,
  COMPTE_RENDU_MISSION_MAX,
  CONSIGNE_MISSION_MAX,
  CONSTATS_MISSION,
  missionOuverte,
  missionsPour,
  type ConstatMission,
  type EtatMissionZone,
  type MissionMaj,
  type MissionZone,
  type ZoneSurveillance,
} from "../../domain/surveillance";
import TexteDictable from "../components/TexteDictable";
import TexteTraduisible from "../components/TexteTraduisible";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { ErreurChargement } from "./suiviPlan";
import { Badge, Drawer, Empty, Field, ProMap, RaisonBouton, type Tone } from "./ui";
import { useToast } from "./useToast";
import { COULEUR_ETAT, empriseDeMission, TONE_ETAT, type Emprise } from "./zonesSurveillance";
import "./suivi.css";

const TONE_MISSION: Record<EtatMissionZone, Tone> = { a_faire: "warning", en_cours: "info", faite: "success", annulee: "neutral" };

/** Zoom où le cercle tient à l'écran. */
const zoomPour = (m: number) => Math.max(10, Math.min(16, Math.round(16 - Math.log2(m / 150))));

/** Carte de la zone : son cercle coloré selon l'état ; une zone sans tracé (tout le territoire) est repérée par le
 *  centre de son territoire. */
export function CarteZone({ zone: z, height = 260 }: { zone: Emprise; height?: number }) {
  const { t } = useI18n();
  const couleur = COULEUR_ETAT[z.etat];
  const etiquette = `${z.libelle} · ${t(`zs.etat.${z.etat}`)}`;
  if (z.latitude !== null && z.longitude !== null && z.rayon_m) {
    const centre: [number, number] = [z.latitude, z.longitude];
    const zoom = zoomPour(z.rayon_m);
    return (
      <ProMap
        // Leaflet ne suit pas un changement de centre ou de zoom : la carte est refaite quand la zone change.
        key={`${z.id}-${zoom}-${z.etat}`}
        height={height}
        center={centre}
        zoom={zoom}
        zones={[{ id: `zone-${z.id}`, pos: centre, radius: z.rayon_m, color: couleur, label: etiquette, sub: z.territoire, solid: true }]}
        points={[{ id: `centre-${z.id}`, pos: centre, color: couleur, label: etiquette, size: 8 }]}
      />
    );
  }
  if (z.territoire_latitude !== null && z.territoire_longitude !== null) {
    const centre: [number, number] = [z.territoire_latitude, z.territoire_longitude];
    return (
      <>
        <p className="pro-sub">{t("zs.mapWhole", { t: z.territoire })}</p>
        <ProMap
          key={`${z.id}-territoire-${z.etat}`}
          height={height}
          center={centre}
          zoom={z.territoireType === "wilaya" ? 9 : 13}
          points={[{ id: `centre-${z.id}`, pos: centre, color: couleur, label: etiquette, sub: z.territoire }]}
        />
      </>
    );
  }
  return <p className="pro-sub">{t("zs.mapNone")}</p>;
}

/* ---------------------------------------------------------------- PCO : envoyer des agents */

/** Le PCO choisit la mission prédéfinie (selon l'état de la zone), ses agents disponibles et dicte une consigne.
 *  `missionInitiale` : mission déjà cochée (ex. « Interdire l'accès » depuis une zone interdite confiée au module 2). */
export function EnvoyerAgents({
  zone: z,
  onClose,
  missionInitiale,
}: {
  zone: ZoneSurveillance;
  onClose: () => void;
  missionInitiale?: string;
}) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const agents = useAgentsMission(z.zone_id, true);
  const missions = missionsPour(z.etat);
  const [code, setCode] = useState<string | null>(
    missionInitiale && missions.includes(missionInitiale) ? missionInitiale : missions.length === 1 ? missions[0] : null,
  );
  const [choisis, setChoisis] = useState<number[]>([]);
  const [consigne, setConsigne] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const liste = agents.data ?? [];
  const envoyables = liste.filter((a) => a.disponible);
  const indisponibles = liste.filter((a) => !a.disponible);
  const basculer = (id: number) => setChoisis((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id]));

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!code) {
      setErreur(t("zs.sendErrorMission"));
      return;
    }
    if (choisis.length === 0 || choisis.length > AGENTS_PAR_ENVOI_MAX) {
      setErreur(t("zs.sendErrorAgents", { max: AGENTS_PAR_ENVOI_MAX }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      const envoyees = await surveillanceActions.envoyer(z.zone_id, code, choisis, consigne.trim());
      notify(t("zs.sendOk", { n: envoyees.length }));
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("zs.sendTitle")}
      onClose={onClose}
      footer={
        <div className="pro-form__actions">
          <button type="button" className={btn(space, "soft")} onClick={onClose}>
            {t("common.cancel")}
          </button>
          <button type="submit" form="zs-envoi-form" className={btn(space, "primary")} disabled={pending || !code || choisis.length === 0}>
            {pending ? t("sp.sending") : t("zs.sendConfirm", { n: choisis.length })}
          </button>
        </div>
      }
    >
      <form id="zs-envoi-form" className="pro-form" onSubmit={submit} noValidate>
        <p className="pro-sub is-wide">{t("zs.sendLead")}</p>
        <p className="is-wide">
          <strong>{z.libelle}</strong> · <Badge tone={TONE_ETAT[z.etat]}>{t(`zs.etat.${z.etat}`)}</Badge>
        </p>
        <fieldset className="is-wide pro-fieldset">
          <legend className="pro-field__label">{t("zs.sendMission")}</legend>
          <div className="pro-choice-grid" role="radiogroup" aria-label={t("zs.sendMission")}>
            {missions.map((m) => (
              <label key={m} className={`pro-choice${code === m ? " is-active" : ""}`}>
                <input type="radio" name="zs-mission" checked={code === m} onChange={() => setCode(m)} />
                <span>{t(`zs.mission.${m}`)}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <fieldset className="is-wide pro-fieldset">
          <legend className="pro-field__label">{t("zs.sendAgents", { n: envoyables.filter((a) => !a.en_mission).length })}</legend>
          {agents.error && <ErreurChargement message={agents.error} onReload={agents.reload} />}
          {!agents.data && !agents.error && <p className="pro-sub">{t("s3.loading")}</p>}
          {agents.data && envoyables.length === 0 && <Empty>{t("zs.sendNoAgent")}</Empty>}
          {envoyables.length > 0 && (
            <div className="pro-choice-grid">
              {envoyables.map((a) => (
                <label key={a.id} className={`pro-choice${choisis.includes(a.id) ? " is-active" : ""}${a.en_mission ? " is-disabled" : ""}`}>
                  <input type="checkbox" checked={choisis.includes(a.id)} disabled={a.en_mission} onChange={() => basculer(a.id)} />
                  <span>
                    {a.nom_complet}
                    {a.en_mission && <small className="pro-sub"> · {t("zs.sendBusy")}</small>}
                  </span>
                </label>
              ))}
            </div>
          )}
          {indisponibles.length > 0 && (
            <details className="pro-plus">
              <summary>{t("zs.sendUnavailable", { n: indisponibles.length })}</summary>
              <ul>
                {indisponibles.map((a) => (
                  <li key={a.id}>{a.nom_complet}</li>
                ))}
              </ul>
            </details>
          )}
        </fieldset>
        <Field label={t("zs.consigne")} hint={t("zs.consigneHint", { max: CONSIGNE_MISSION_MAX })} wide>
          <TexteDictable rows={3} maxLength={CONSIGNE_MISSION_MAX} value={consigne} onChange={setConsigne} />
        </Field>
        {erreur && (
          <p className="pro-banner tone-danger is-compact is-wide" role="alert">
            {erreur}
          </p>
        )}
      </form>
    </Drawer>
  );
}

/* ---------------------------------------------------------------- PCO et PCF : suivi des missions */

function CompteRendu({ mission: m }: { mission: MissionZone }) {
  const { t, lang } = useI18n();
  if (!m.constat) return null;
  return (
    <div className="pro-callout">
      <strong>{m.compte_rendu_le ? t("zs.reportAt", { date: formatDateTime(m.compte_rendu_le, lang) }) : t("zs.report")}</strong>
      <span> : {t(`zs.constat.${m.constat}`)}</span>
      {m.compte_rendu && <TexteTraduisible className="suivi-texte" texte={m.compte_rendu} />}
    </div>
  );
}

/** Missions de la zone pour le PCO et le PCF des modules 1 et 2 : agents, mission, état et compte rendu. */
export function MissionsZoneVue({ zone: z }: { zone: ZoneSurveillance }) {
  const { t, lang } = useI18n();
  const missions = useMissionsZone(z.zone_id, z.peut_suivre_missions);
  const liste = missions.data ?? [];
  return (
    <section className="op-section">
      <h4>{t("zs.missions", { n: liste.length })}</h4>
      {missions.error && <ErreurChargement message={missions.error} onReload={missions.reload} />}
      {missions.data && liste.length === 0 && <p className="pro-sub">{t("zs.missionsNone")}</p>}
      {liste.length > 0 && (
        <ul className="orsec-cards">
          {liste.map((m) => (
            <li key={m.id} className={`orsec-card${missionOuverte(m.etat) ? "" : " is-done"}`}>
              <div className="orsec-card__head">
                <strong>{t(`zs.mission.${m.code}`)}</strong>
                <Badge tone={TONE_MISSION[m.etat]}>{t(`zs.missionEtat.${m.etat}`)}</Badge>
              </div>
              <p className="orsec-card__meta">
                {m.agent.nom_complet}
                {m.agent.telephone && (
                  <>
                    {" "}
                    (<a href={`tel:${m.agent.telephone}`}>{m.agent.telephone}</a>)
                  </>
                )}
                {" · "}
                {t("zs.missionBy", { who: m.emetteur.nom_complet, date: formatDateTime(m.cree_le, lang) })}
              </p>
              {m.consigne && <p className="suivi-texte">{m.consigne}</p>}
              <CompteRendu mission={m} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------- agent : « Mes tâches » */

export function MesMissionsZone() {
  const { t } = useI18n();
  const missions = useMesMissionsZone();
  const [voirFinies, setVoirFinies] = useState(false);
  const liste = missions.data ?? [];
  const ouvertes = liste.filter((m) => missionOuverte(m.etat));
  const finies = liste.filter((m) => !missionOuverte(m.etat));
  // Rien à montrer tant qu'aucun agent n'a jamais été envoyé sur une zone : l'écran reste léger.
  if (missions.data && liste.length === 0) return null;
  return (
    <section className="op-section" aria-label={t("zs.my.title")}>
      <h2 className="op-h2">{t("zs.my.title")}</h2>
      {missions.error && <ErreurChargement message={missions.error} onReload={missions.reload} />}
      {missions.data && ouvertes.length === 0 && <Empty>{t("zs.my.none")}</Empty>}
      <ul className="orsec-cards">
        {ouvertes.map((m) => (
          <MissionAgentCard key={m.id} mission={m} />
        ))}
      </ul>
      {finies.length > 0 && (
        <>
          <button type="button" className="rc-link" onClick={() => setVoirFinies((v) => !v)} aria-expanded={voirFinies}>
            {voirFinies ? t("zs.my.hide") : t("zs.my.done", { n: finies.length })}
          </button>
          {voirFinies && (
            <ul className="orsec-cards">
              {finies.map((m) => (
                <MissionAgentCard key={m.id} mission={m} />
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}

function MissionAgentCard({ mission: m }: { mission: MissionZone }) {
  const { t, lang } = useI18n();
  const { notify, fail } = useToast();
  const [constat, setConstat] = useState<ConstatMission | null>(null);
  const [precision, setPrecision] = useState("");
  const [pending, setPending] = useState(false);
  const ouverte = missionOuverte(m.etat);
  // « Faite » exige un compte rendu : déjà envoyé, ou choisi maintenant (il part avec).
  const peutFinir = Boolean(m.constat || constat);

  async function envoyer(maj: MissionMaj, message: string) {
    // Une précision part toujours avec son constat (le serveur refuse l'une sans l'autre) : sans constat choisi,
    // rien n'est envoyé et le texte dicté reste dans le champ.
    if (precision.trim() && !constat) {
      fail(t("zs.my.errorConstat"));
      return;
    }
    setPending(true);
    try {
      await surveillanceActions.majMission(m.id, maj);
      notify(message);
      setConstat(null);
      setPrecision("");
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  const compteRendu = (): MissionMaj => (constat ? { constat, precision: precision.trim() } : {});

  return (
    <li className={`orsec-card${ouverte ? (m.zone_etat === "interdite" ? " is-urgent" : "") : " is-done"}`}>
      <div className="orsec-card__head">
        <span className="op-row__ref">{t("zs.my.zone", { zone: m.zone_libelle, t: m.zone_territoire, etat: t(`zs.etat.${m.zone_etat}`) })}</span>
        <Badge tone={TONE_MISSION[m.etat]}>{t(`zs.missionEtat.${m.etat}`)}</Badge>
      </div>
      <h3 className="orsec-card__title">{t(`zs.mission.${m.code}`)}</h3>
      {m.consigne && <TexteTraduisible className="orsec-card__desc" texte={m.consigne} />}
      <p className="orsec-card__meta">
        {t("zs.my.from", { who: m.emetteur.nom_complet })} · {formatDateTime(m.cree_le, lang)}
        {m.emetteur.telephone && (
          <>
            {" · "}
            <a href={`tel:${m.emetteur.telephone}`}>{t("zs.my.call", { tel: m.emetteur.telephone })}</a>
          </>
        )}
      </p>
      {ouverte && <CarteZone zone={empriseDeMission(m)} height={220} />}
      {m.etat === "annulee" && <p className="pro-banner tone-info is-compact">{t("zs.my.cancelled")}</p>}
      <CompteRendu mission={m} />
      {ouverte && (
        <>
          <fieldset className="pro-fieldset">
            <legend className="pro-field__label">{t("zs.my.constat")}</legend>
            <div className="pro-choice-grid" role="radiogroup" aria-label={t("zs.my.constat")}>
              {CONSTATS_MISSION.map((c) => (
                <label key={c} className={`pro-choice${constat === c ? " is-active" : ""}`}>
                  <input type="radio" name={`zs-constat-${m.id}`} checked={constat === c} onChange={() => setConstat(c)} />
                  <span>{t(`zs.constat.${c}`)}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <label className="pro-field is-wide">
            <span className="pro-field__label">{t("zs.my.precision")}</span>
            <TexteDictable rows={3} maxLength={COMPTE_RENDU_MISSION_MAX} value={precision} onChange={setPrecision} />
            <span className="pro-field__hint">{t("zs.my.precisionHint", { max: COMPTE_RENDU_MISSION_MAX })}</span>
          </label>
          <div className="orsec-card__actions">
            {m.etat === "a_faire" && (
              <button type="button" className="rc-btn rc-btn--primary" disabled={pending}
                onClick={() => void envoyer({ etat: "en_cours", ...compteRendu() }, t("zs.my.started"))}>
                {t("zs.my.start")}
              </button>
            )}
            <button type="button" className="rc-btn rc-btn--soft" disabled={pending || !constat}
              title={!constat ? t("zs.my.errorConstat") : undefined}
              onClick={() => void envoyer(compteRendu(), t("zs.my.sent"))}>
              {t("zs.my.send")}
            </button>
            <button type="button" className="rc-btn rc-btn--primary" disabled={pending || !peutFinir}
              title={!peutFinir ? t("zs.my.finishHint") : undefined}
              onClick={() => void envoyer({ etat: "faite", ...compteRendu() }, t("zs.my.finished"))}>
              {t("zs.my.finish")}
            </button>
          </div>
          <RaisonBouton texte={!peutFinir ? t("zs.my.finishHint") : !constat ? t("zs.my.errorConstat") : null} />
        </>
      )}
    </li>
  );
}
