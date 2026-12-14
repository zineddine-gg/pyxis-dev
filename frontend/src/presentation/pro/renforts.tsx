// Renforts (OC-11) : la Protection civile choisit un ou plusieurs modules de l'intervention et leurs missions (des
// suggestions toutes prêtes, modifiables), le module répond, ses agents cochent, la Protection civile suit en direct
// et dit à la fin ce qui a été utile.
// L1 (décret 19-59, art. 32 et 39) : la demande du PCO passe d'abord par son PCF, qui la valide (elle part alors au
// module demandé) ou la refuse avec un motif prédéfini ; demandée par le PCF lui-même, elle part aussitôt.

import { useEffect, useState } from "react";
import { useI18n } from "../../application/i18n";
import { nomType } from "../../application/libelles";
import { useNomModule } from "../../application/nomModule";
import { interventionActions, renfortActions, useOptionsRenfort, useRenfortsAValider } from "../../application/orsec";
import { errorMessage } from "../../application/useAsync";
import {
  MOTIFS_REJET_RENFORT,
  URGENCES,
  type EtatMission,
  type Intervention,
  type MissionDemandee,
  type MissionRenfort,
  type MotifRejetRenfort,
  type OptionRenfort,
  type Renfort,
  type RenfortRecu,
  type SignalementResume,
  type UrgenceRenfort,
} from "../../domain/orsec";
import PhrasesRapides from "../components/PhrasesRapides";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { erreurMotif, PRECISION_AUTRE_MIN, PRECISION_MOTIF_MAX } from "../../domain/suiviPlan";
import { Badge, Chips, Drawer, Field, MAP_COLORS, ProMap, type Tone } from "./ui";
import { useToast } from "./useToast";
import "./renforts.css";

type Point = [number, number];

const RAYONS = [100, 200, 500, 1000, 2000, 5000];
const rayonTexte = (m: number) => (m < 1000 ? `${m} m` : `${String(m / 1000).replace(".", ",")} km`);
/** Zoom où le cercle tient à l'écran. */
const zoomPour = (m: number | null) => (m ? Math.max(10, Math.min(16, Math.round(16 - Math.log2(m / 150)))) : 14);

/* ---------------------------------------------------------------- carte : périmètre et rendez-vous */

export function CarteRenfort({
  lieu,
  rayon,
  rdv,
  height = 220,
  onPick,
}: {
  lieu: Point;
  rayon: number | null;
  rdv: Point | null;
  height?: number;
  onPick?: (p: Point) => void;
}) {
  const { t } = useI18n();
  const zoom = zoomPour(rayon);
  return (
    <ProMap
      // Leaflet ne suit pas un changement de centre ou de zoom : la carte est refaite quand le rayon change d'échelle.
      key={`${lieu.join()}-${zoom}`}
      height={height}
      center={lieu}
      zoom={zoom}
      zones={rayon ? [{ id: "perimetre", pos: lieu, radius: rayon, color: MAP_COLORS.danger, label: t("rnf.perimetre", { r: rayonTexte(rayon) }), solid: true }] : []}
      points={[
        { id: "lieu", pos: lieu, color: MAP_COLORS.danger, label: t("rnf.lieuSignalement") },
        ...(rdv ? [{ id: "rdv", pos: rdv, color: MAP_COLORS.info, label: t("rnf.pointRdv"), size: 10 }] : []),
      ]}
      onPick={onPick}
    />
  );
}

const lieuDe = (s: SignalementResume): Point | null => (s.latitude !== null && s.longitude !== null ? [s.latitude, s.longitude] : null);

/** Périmètre, rendez-vous et carte d'une demande (module demandé et agents). */
export function LieuRenfort({ renfort: r, signalement: s }: { renfort: Renfort; signalement: SignalementResume }) {
  const { t } = useI18n();
  const [carte, setCarte] = useState(false);
  const lieu = lieuDe(s);
  const rdv: Point | null = r.rdv_lat !== null && r.rdv_lng !== null ? [r.rdv_lat, r.rdv_lng] : null;
  if (!r.perimetre_rayon_m && !rdv && !r.rdv_texte) return null;
  return (
    <div className="renfort-lieu">
      {r.perimetre_rayon_m && (
        <p>
          <strong>{t("rnf.perimetreLabel")}</strong> {t("rnf.autourDuLieu", { r: rayonTexte(r.perimetre_rayon_m) })}
        </p>
      )}
      {(rdv || r.rdv_texte) && (
        <p>
          <strong>{t("rnf.rdvLabel")}</strong> {r.rdv_texte ?? t("rnf.rdvCarte")}
        </p>
      )}
      {(lieu ?? rdv) && (
        <details className="pro-plus" onToggle={(e) => setCarte(e.currentTarget.open)}>
          <summary>{t("rnf.voirCarte")}</summary>
          {carte && <CarteRenfort lieu={(lieu ?? rdv) as Point} rayon={lieu ? r.perimetre_rayon_m : null} rdv={rdv} />}
        </details>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- une demande : état et missions */

const TON_RENFORT: Record<Renfort["etat"], Tone> = {
  a_valider: "warning",
  rejetee: "danger",
  envoyee: "warning",
  acceptee: "success",
  refusee: "danger",
  annulee: "neutral",
};
const TON_MISSION: Record<EtatMission, Tone> = { a_faire: "neutral", en_cours: "info", faite: "success" };

export function UrgenceBadge({ urgence }: { urgence: UrgenceRenfort }) {
  const { t } = useI18n();
  return <Badge tone={urgence === "immediat" ? "danger" : "info"}>{t(`dom.urgence.${urgence}`)}</Badge>;
}

export function MissionsListe({ missions, sansEtat = false }: { missions: MissionRenfort[]; sansEtat?: boolean }) {
  const { t, lang } = useI18n();
  return (
    <ul className="renfort-missions">
      {missions.map((m) => (
        <li key={m.id} className={`is-${m.etat}`}>
          <span className="renfort-missions__texte">{m.texte}</span>
          {!sansEtat && <Badge tone={TON_MISSION[m.etat]}>{t(`dom.etatMission.${m.etat}`)}</Badge>}
          {m.etat_le && (
            <span className="pro-sub">
              {m.agent} · {formatDateTime(m.etat_le, lang)}
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}

/** Carte d'un renfort pour la Protection civile : réponse du module et avancement des missions. */
export function RenfortCard({ renfort: r }: { renfort: Renfort }) {
  const { t } = useI18n();
  const nomModule = useNomModule();
  const faites = r.missions.filter((m) => m.etat === "faite").length;
  const part = r.missions.length ? Math.round((faites / r.missions.length) * 100) : 0;
  return (
    <article className={`renfort-carte is-${r.etat}`}>
      <header>
        <strong>
          {r.module.numero}. {nomModule(r.module.numero, r.module.nom)}
        </strong>
        <span className="op-inline">
          {r.urgence === "immediat" && (r.etat === "envoyee" || r.etat === "a_valider") && <UrgenceBadge urgence={r.urgence} />}
          <Badge tone={TON_RENFORT[r.etat]}>{t(`dom.etatRenfort.${r.etat}`)}</Badge>
        </span>
      </header>
      {r.etat === "a_valider" && (
        <p className="pro-banner tone-warning is-compact">
          {r.relances_pcf ? t("rnf.aValiderBanniereRelances", { n: r.relances_pcf }) : t("rnf.aValiderBanniere")}
        </p>
      )}
      {r.etat === "rejetee" && (
        <p className="pro-banner tone-danger is-compact">
          <strong>{r.valide_par ? t("rnf.refusePcfPar", { nom: r.valide_par.nom_complet }) : t("rnf.refusePcf")}</strong> {r.motif_rejet}
        </p>
      )}
      {r.validation === "pcf" && r.valide_par && r.etat !== "rejetee" && (
        <p className="pro-sub">{t("rnf.validePcf", { nom: r.valide_par.nom_complet })}</p>
      )}
      {r.validation === "sans_reponse" && <p className="pro-sub">{t("ren.transmisOffice", { n: r.relances_pcf ?? 0 })}</p>}
      {r.validation === "sans_pcf" && <p className="pro-sub">{t("ren.transmisSansPcf")}</p>}
      {/* L4 : renfort décidé par le PCF du module demandé, et moyens envoyés avec ses agents. */}
      {r.circuit === "pcf" && <p className="pro-sub">{t("dp.renfort.parPcf")}</p>}
      {!!r.moyens_envoyes?.length && (
        <p className="pro-sub">
          {t("dp.renfort.moyensEnvoyes", {
            liste: r.moyens_envoyes.map((m) => `${m.quantite_envoyee ?? 0} × ${m.libelle}`).join(", "),
          })}
        </p>
      )}
      {r.etat === "refusee" && (
        <p className="pro-banner tone-danger is-compact">
          <strong>{t("rnf.impossible")}</strong> {r.motif_refus}
        </p>
      )}
      {r.repondu_par && (
        <p className="pro-sub">
          {t("rnf.reponseDe", { nom: r.repondu_par.nom_complet })}
          {r.repondu_par.telephone && (
            <>
              {" "}
              (<a href={`tel:${r.repondu_par.telephone}`}>{r.repondu_par.telephone}</a>)
            </>
          )}
        </p>
      )}
      {r.missions.length > 0 && (
        <>
          {r.etat === "acceptee" && (
            <div className="renfort-progres" role="progressbar" aria-valuemin={0} aria-valuemax={r.missions.length} aria-valuenow={faites}
              aria-label={t("rnf.missionsFaitesModule", { n: r.module.numero })}>
              <i style={{ inlineSize: `${part}%` }} />
              <span>
                {t("rnf.progres", { faites, total: r.missions.length })}
              </span>
            </div>
          )}
          <MissionsListe missions={r.missions} sansEtat={r.etat !== "acceptee"} />
        </>
      )}
      {r.message && <p className="pro-sub">{t("rnf.message", { m: r.message })}</p>}
    </article>
  );
}

/** Ce que la Protection civile demande, vu par le module demandé. */
export function RenfortDemande({ renfort: r, signalement }: { renfort: Renfort; signalement: SignalementResume }) {
  const { t } = useI18n();
  return (
    <section className={`renfort-carte is-recue${r.urgence === "immediat" ? " is-immediat" : ""}`} aria-label={t("rnf.demande")}>
      <header>
        <strong>{t("rnf.pcVousDemande")}</strong>
        <UrgenceBadge urgence={r.urgence} />
      </header>
      <MissionsListe missions={r.missions} />
      {r.message && <p className="renfort-message">« {r.message} »</p>}
      <LieuRenfort renfort={r} signalement={signalement} />
      <p className="pro-sub">
        {t("rnf.demandePar", { nom: r.demandeur.nom_complet })}
        {r.demandeur.telephone && (
          <>
            {" "}
            (<a href={`tel:${r.demandeur.telephone}`}>{r.demandeur.telephone}</a>)
          </>
        )}
      </p>
    </section>
  );
}

/* ---------------------------------------------------------------- composer une demande */

type Brouillon = { missions: MissionDemandee[]; message: string };

function ModuleBrouillon({
  option,
  brouillon,
  onChange,
}: {
  option: OptionRenfort;
  brouillon: Brouillon;
  onChange: (b: Brouillon) => void;
}) {
  const { t } = useI18n();
  const nomModule = useNomModule();
  const [libre, setLibre] = useState("");
  const { missions } = brouillon;
  const choisie = (code: string) => missions.some((m) => m.code === code);
  const basculer = (code: string, texte: string) =>
    onChange({ ...brouillon, missions: choisie(code) ? missions.filter((m) => m.code !== code) : [...missions, { code, texte }] });
  const ajouterLibre = () => {
    const texte = libre.trim();
    if (texte.length < 3) return;
    onChange({ ...brouillon, missions: [...missions, { code: null, texte }] });
    setLibre("");
  };

  return (
    <section className="renfort-module" aria-label={nomModule(option.module.numero, option.module.nom)}>
      <h3>
        {option.module.numero}. {nomModule(option.module.numero, option.module.nom)}
      </h3>
      <p className="pro-sub">{t("rnf.touchez")}</p>
      <div className="renfort-suggestions">
        {option.suggestions.map((s) => (
          <button
            key={s.code}
            type="button"
            className={choisie(s.code) ? "is-active" : ""}
            aria-pressed={choisie(s.code)}
            title={s.reference}
            onClick={() => basculer(s.code, s.texte)}
          >
            <span>{s.texte}</span>
            <em>{t(s.origine === "dpc" ? "rnf.origine.dpc" : "rnf.origine.equipe")}</em>
          </button>
        ))}
      </div>
      {missions.length > 0 && (
        <>
          <p className="pro-field__label">{t("rnf.aEnvoyer", { n: missions.length })}</p>
          <ul className="renfort-envoi">
            {missions.map((m, index) => (
              <li key={m.code ?? `libre-${index}`}>
                <TexteDictable
                  rows={1}
                  aria-label={t("rnf.mission", { n: index + 1 })}
                  value={m.texte}
                  maxLength={300}
                  onChange={(texte) =>
                    onChange({ ...brouillon, missions: missions.map((x, i) => (i === index ? { ...x, texte } : x)) })
                  }
                />
                <button type="button" className="rc-btn rc-btn--soft rc-btn--small" aria-label={t("rnf.retirerMission")}
                  onClick={() => onChange({ ...brouillon, missions: missions.filter((_, i) => i !== index) })}>
                  {t("rnf.retirer")}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      <div className="pro-inline-form">
        <TexteDictable
          rows={1}
          aria-label={t("rnf.autreMission")}
          placeholder={t("rnf.autreMissionPh")}
          value={libre}
          maxLength={300}
          onChange={setLibre}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              ajouterLibre();
            }
          }}
        />
        <button type="button" className="rc-btn rc-btn--soft rc-btn--small" disabled={libre.trim().length < 3} onClick={ajouterLibre}>
          {t("rnf.ajouter")}
        </button>
      </div>
      <details className="pro-plus">
        <summary>{t("rnf.ajouterMessage")}</summary>
        <PhrasesRapides groupe="messageRenfort" value={brouillon.message ?? ""} onChange={(message) => onChange({ ...brouillon, message })} maxLength={1000} />
        <TexteDictable rows={2} maxLength={1000} value={brouillon.message} onChange={(message) => onChange({ ...brouillon, message })} />
      </details>
    </section>
  );
}

/** Clé i18n de l'état d'un module dans la liste des modules demandables (null : rien à signaler). */
function etatOption(o: OptionRenfort): string | null {
  if (!o.joignable) return "rnf.etat.injoignable";
  const etat = o.derniere?.etat;
  if (etat === "a_valider" || etat === "rejetee" || etat === "envoyee" || etat === "acceptee" || etat === "refusee") {
    return `rnf.etat.${etat}`;
  }
  return null;
}

// Choix de l'application : une mission qui contient l'un de ces mots fait proposer le rayon du périmètre. Les missions
// sont reçues en français ; une mission dictée en arabe peut employer « المحيط ».
const MOTS_PERIMETRE = ["périmètre", "المحيط"];

export function DemanderRenforts({ intervention: i, onClose }: { intervention: Intervention; onClose: () => void }) {
  const { t, lang } = useI18n();
  const nomModule = useNomModule();
  const { notify } = useToast();
  const options = useOptionsRenfort(i.id);
  const [brouillons, setBrouillons] = useState<Record<number, Brouillon>>({});
  const [urgence, setUrgence] = useState<UrgenceRenfort>("des_que_possible");
  const [rayon, setRayon] = useState<number | null>(null);
  const [rdv, setRdv] = useState<Point | null>(null);
  const [rdvTexte, setRdvTexte] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const lieu = lieuDe(i.signalement);
  const modules = options.data?.modules ?? [];
  const choisis = modules.filter((o) => brouillons[o.module.id]);
  const total = choisis.reduce((n, o) => n + brouillons[o.module.id].missions.length, 0);
  const sansMission = choisis.filter((o) => brouillons[o.module.id].missions.length === 0);
  const parlePerimetre = choisis.some((o) => brouillons[o.module.id].missions.some((m) => MOTS_PERIMETRE.some((mot) => m.texte.toLowerCase().includes(mot))));

  const basculer = (id: number) =>
    setBrouillons((b) => {
      const { [id]: retire, ...reste } = b;
      return retire ? reste : { ...b, [id]: { missions: [], message: "" } };
    });

  async function envoyer() {
    setErr(null);
    if (sansMission.length) {
      setErr(t("rnf.sansMission", { modules: sansMission.map((o) => nomModule(o.module.numero, o.module.nom)).join(", ") }));
      return;
    }
    setPending(true);
    try {
      const resultat = await renfortActions.demander(i.id, {
        renforts: choisis.map((o) => ({
          module_id: o.module.id,
          missions: brouillons[o.module.id].missions,
          message: brouillons[o.module.id].message.trim() || null,
        })),
        urgence,
        perimetre_rayon_m: rayon,
        rdv_lat: rdv?.[0] ?? null,
        rdv_lng: rdv?.[1] ?? null,
        rdv_texte: rdvTexte.trim() || null,
      });
      const aValider = resultat.appuis.filter((a) => a.etat === "a_valider").length;
      notify(
        t(aValider ? "rnf.demandesAValider" : "rnf.demandes", { m: choisis.length, n: total }),
      );
      onClose();
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("rnf.titre", { ref: i.reference })}
      onClose={onClose}
      footer={
        <div className="rc-actions">
          <button type="button" className="rc-btn rc-btn--soft" onClick={onClose}>
            {t("rnf.annuler")}
          </button>
          <button
            type="button"
            className={`rc-btn ${urgence === "immediat" ? "rc-btn--danger" : "rc-btn--primary"}`}
            disabled={pending || choisis.length === 0}
            onClick={() => void envoyer()}
          >
            {choisis.length === 0 ? t("rnf.choisirModule") : t("rnf.demander", { n: choisis.length })}
          </button>
        </div>
      }
    >
      <div className="op-drawer">
        {options.error && <p className="pro-banner tone-danger is-compact">{options.error}</p>}
        {options.loading && !options.data && <p className="pro-sub">{t("rnf.chargement")}</p>}
        {options.data && (
          <section>
            <h3 className="op-h3">{t("rnf.etape1")}</h3>
            <p className="pro-sub">
              {t("rnf.etape1Lead", { type: nomType(t, lang, options.data.type_code, options.data.type_libelle) })}
            </p>
            <div className="renfort-modules">
              {modules.map((o) => {
                const etat = etatOption(o);
                const bloque = !o.joignable || o.derniere?.etat === "envoyee" || o.derniere?.etat === "a_valider";
                const actif = !!brouillons[o.module.id];
                return (
                  <button key={o.module.id} type="button" className={actif ? "is-active" : ""} aria-pressed={actif} disabled={bloque}
                    onClick={() => basculer(o.module.id)}>
                    <b>{o.module.numero}</b>
                    <span>
                      {nomModule(o.module.numero, o.module.nom)}
                      {etat && <em>{t(etat)}</em>}
                    </span>
                  </button>
                );
              })}
            </div>
          </section>
        )}

        {choisis.length > 0 && (
          <section>
            <h3 className="op-h3">{t("rnf.etape2")}</h3>
            <p className="pro-sub">
              {t("rnf.etape2Lead")}
            </p>
            {choisis.map((o) => (
              <ModuleBrouillon
                key={o.module.id}
                option={o}
                brouillon={brouillons[o.module.id]}
                onChange={(b) => setBrouillons((tous) => ({ ...tous, [o.module.id]: b }))}
              />
            ))}
          </section>
        )}

        {choisis.length > 0 && (
          <section className="renfort-suite">
            <h3 className="op-h3">{t("rnf.etape3")}</h3>
            <div className="pro-segmented" role="group" aria-label={t("rnf.urgence")}>
              {(Object.keys(URGENCES) as UrgenceRenfort[]).map((u) => (
                <button key={u} type="button" className={urgence === u ? "is-active" : ""} aria-pressed={urgence === u} onClick={() => setUrgence(u)}>
                  {t(`dom.urgence.${u}`)}
                </button>
              ))}
            </div>
            {urgence === "immediat" && <p className="pro-sub">{t("rnf.sirene")}</p>}
            {lieu ? (
              <>
                <p className="pro-field__label">{t("rnf.perimetreAutour")}</p>
                <div className="pro-segmented" role="group" aria-label={t("rnf.rayon")}>
                  <button type="button" className={rayon === null ? "is-active" : ""} aria-pressed={rayon === null} onClick={() => setRayon(null)}>
                    {t("rnf.aucun")}
                  </button>
                  {RAYONS.map((r) => (
                    <button key={r} type="button" className={rayon === r ? "is-active" : ""} aria-pressed={rayon === r} onClick={() => setRayon(r)}>
                      {rayonTexte(r)}
                    </button>
                  ))}
                </div>
                {parlePerimetre && rayon === null && (
                  <p className="pro-banner tone-warning is-compact">{t("rnf.choisirRayon")}</p>
                )}
                <p className="pro-sub">{t("rnf.poserRdv")}</p>
                <CarteRenfort lieu={lieu} rayon={rayon} rdv={rdv} height={260} onPick={(p) => setRdv([p[0], p[1]])} />
                {rdv && (
                  <button type="button" className="rc-btn rc-btn--soft rc-btn--small" onClick={() => setRdv(null)}>
                    {t("rnf.retirerRdv")}
                  </button>
                )}
              </>
            ) : (
              <p className="pro-sub">{t("rnf.sansPosition")}</p>
            )}
            <Field label={t("rnf.rdvMots")}>
              <TexteDictable rows={1} value={rdvTexte} maxLength={200} placeholder={t("rnf.rdvPh")} onChange={setRdvTexte} />
            </Field>
          </section>
        )}
        {err && <p className="pro-banner tone-danger is-compact">{err}</p>}
      </div>
    </Drawer>
  );
}

/* ---------------------------------------------------------------- validation par le PCF (L1) */

/** Le PCF du module qui demande (la Protection civile) : renforts de son PCO à valider ou à refuser avec un motif. */
export function RenfortsAValider() {
  const { t } = useI18n();
  const nomModule = useNomModule();
  const { notify } = useToast();
  const liste = useRenfortsAValider();
  const [refus, setRefus] = useState<RenfortRecu | null>(null);
  const [pending, setPending] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const demandes = liste.data ?? [];
  if (demandes.length === 0) return null;

  async function valider(r: RenfortRecu) {
    setErr(null);
    setPending(r.id);
    try {
      await renfortActions.valider(r.id);
      notify(t("ren.valide", { n: r.module.numero }));
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(null);
    }
  }

  return (
    <section className="op-section" aria-label={t("ren.aValider", { n: demandes.length })}>
      <h2 className="op-h3">{t("ren.aValider", { n: demandes.length })}</h2>
      <p className="pro-sub">{t("ren.aValiderLead")}</p>
      {err && <p className="pro-banner tone-danger is-compact">{err}</p>}
      {demandes.map((r) => (
        <article key={r.id} className={`renfort-carte is-recue${r.urgence === "immediat" ? " is-immediat" : ""}`}>
          <header>
            <strong>{t("ren.module", { n: r.module.numero, nom: nomModule(r.module.numero, r.module.nom) })}</strong>
            <span className="op-inline">
              <UrgenceBadge urgence={r.urgence} />
              {!!r.relances_pcf && <Badge tone="warning">{t("ren.relances", { n: r.relances_pcf })}</Badge>}
            </span>
          </header>
          <p className="pro-sub">
            {r.demande_reference} · {r.signalement.categorie_libelle} — {r.signalement.commune} ·{" "}
            {t("ren.demandePar", { nom: r.demandeur.nom_complet })}
          </p>
          <MissionsListe missions={r.missions} sansEtat />
          {r.message && <p className="renfort-message">« {r.message} »</p>}
          <LieuRenfort renfort={r} signalement={r.signalement} />
          <div className="rc-actions">
            <button type="button" className="rc-btn rc-btn--soft rc-btn--small" disabled={pending !== null} onClick={() => setRefus(r)}>
              {t("ren.refuser")}
            </button>
            <button type="button" className="rc-btn rc-btn--primary rc-btn--small" disabled={pending !== null} onClick={() => void valider(r)}>
              {t("ren.valider")}
            </button>
          </div>
        </article>
      ))}
      {refus && <RefusRenfortDialog renfort={refus} onClose={() => setRefus(null)} />}
    </section>
  );
}

/** Refus motivé du PCF : motif prédéfini et précision dictable (obligatoire pour « autre »). */
function RefusRenfortDialog({ renfort: r, onClose }: { renfort: RenfortRecu; onClose: () => void }) {
  const { t } = useI18n();
  const { notify } = useToast();
  const [motif, setMotif] = useState<MotifRejetRenfort | "">("");
  const [precision, setPrecision] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function envoyer() {
    const invalide = erreurMotif(motif, precision);
    if (invalide === "choisir" || !motif) {
      setErr(t("sp.mod.reasonError"));
      return;
    }
    if (invalide === "preciser") {
      setErr(t("sp.mod.precisionError", { min: PRECISION_AUTRE_MIN, max: PRECISION_MOTIF_MAX }));
      return;
    }
    setErr(null);
    setPending(true);
    try {
      await renfortActions.rejeter(r.id, motif, precision.trim());
      notify(t("ren.refuse"));
      onClose();
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("ren.refusTitre", { n: r.module.numero })}
      onClose={onClose}
      footer={
        <div className="rc-actions">
          <button type="button" className="rc-btn rc-btn--soft" onClick={onClose}>
            {t("s3.cancel")}
          </button>
          <button type="button" className="rc-btn rc-btn--danger" disabled={pending} onClick={() => void envoyer()}>
            {t("ren.refuser")}
          </button>
        </div>
      }
    >
      <div className="pro-form">
        <p className="pro-sub is-wide">{t("ren.refusLead")}</p>
        <Field label={t("sp.mod.reason")} hint={t("sp.mod.reasonHint")} wide>
          <Chips<MotifRejetRenfort | "">
            label={t("sp.mod.reason")}
            value={motif}
            onChange={setMotif}
            options={MOTIFS_REJET_RENFORT.map((code) => ({ value: code, label: t(`ren.motif.${code}`) }))}
          />
        </Field>
        <Field
          label={t(motif === "autre" ? "sp.mod.precisionAutre" : "sp.mod.precision")}
          hint={t("sp.mod.precisionHint", { max: PRECISION_MOTIF_MAX })}
          wide
        >
          <TexteDictable rows={2} maxLength={PRECISION_MOTIF_MAX} value={precision} onChange={setPrecision} />
        </Field>
        {err && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{err}</p>}
      </div>
    </Drawer>
  );
}

/* ---------------------------------------------------------------- clôture : ce qui a été utile */

export function CloturerAvecAvis({ intervention: i, onClose }: { intervention: Intervention; onClose: () => void }) {
  const { t } = useI18n();
  const nomModule = useNomModule();
  const { notify } = useToast();
  const [avis, setAvis] = useState<Record<number, boolean>>({});
  const [commentaire, setCommentaire] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const acceptes = i.appuis.filter((r) => r.etat === "acceptee" && r.missions.length > 0);

  async function cloturer() {
    setErr(null);
    setPending(true);
    try {
      await interventionActions.cloturer(i.id, {
        avis: Object.entries(avis).map(([id, utile]) => ({ mission_id: Number(id), utile })),
        commentaire: commentaire.trim() || null,
      });
      notify(t("rnf.cloturee", { ref: i.reference }));
      onClose();
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("rnf.cloturer", { ref: i.reference })}
      onClose={onClose}
      footer={
        <div className="rc-actions">
          <button type="button" className="rc-btn rc-btn--soft" onClick={onClose}>
            {t("rnf.annuler")}
          </button>
          <button type="button" className="rc-btn rc-btn--primary" disabled={pending} onClick={() => void cloturer()}>
            {t("rnf.maitrisee")}
          </button>
        </div>
      }
    >
      <div className="op-drawer">
        <p>{t("rnf.avisLead")}</p>
        {acceptes.map((r) => (
          <section key={r.id}>
            <h3 className="op-h3">
              {r.module.numero}. {nomModule(r.module.numero, r.module.nom)}
            </h3>
            <ul className="renfort-avis">
              {r.missions.map((m) => (
                <li key={m.id}>
                  <span>{m.texte}</span>
                  <span className="pro-segmented" role="group" aria-label={m.texte}>
                    <button type="button" className={avis[m.id] === true ? "is-active" : ""} aria-pressed={avis[m.id] === true}
                      onClick={() => setAvis((a) => ({ ...a, [m.id]: true }))}>
                      {t("rnf.utile")}
                    </button>
                    <button type="button" className={avis[m.id] === false ? "is-active" : ""} aria-pressed={avis[m.id] === false}
                      onClick={() => setAvis((a) => ({ ...a, [m.id]: false }))}>
                      {t("rnf.pasUtile")}
                    </button>
                  </span>
                </li>
              ))}
            </ul>
          </section>
        ))}
        <Field label={t("rnf.commentaire")} wide>
          <PhrasesRapides groupe="avisRenfort" value={commentaire} onChange={setCommentaire} maxLength={2000} />
          <TexteDictable rows={3} maxLength={2000} value={commentaire} onChange={setCommentaire} />
        </Field>
        {err && <p className="pro-banner tone-danger is-compact">{err}</p>}
      </div>
    </Drawer>
  );
}

/* ---------------------------------------------------------------- agent envoyé en renfort */

/** Prochain état d'une mission cochée par l'agent et clé i18n du bouton. */
const SUITE: Partial<Record<EtatMission, [Exclude<EtatMission, "a_faire">, string]>> = {
  a_faire: ["en_cours", "rnf.commencer"],
  en_cours: ["faite", "rnf.fait"],
};

/** Missions à cocher par l'agent. `onMaj` garde l'action sur le téléphone s'il n'y a pas de réseau. */
export function MissionsAgent({
  renforts,
  signalement,
  fige,
  onMaj,
}: {
  renforts: Renfort[];
  signalement: SignalementResume;
  fige: boolean;
  onMaj: (mission: MissionRenfort, etat: Exclude<EtatMission, "a_faire">) => Promise<void>;
}) {
  const { t } = useI18n();
  const [pending, setPending] = useState<number | null>(null);
  if (renforts.length === 0) return null;
  return (
    <div className="renfort-agent">
      <span className="pro-field__label">{t("rnf.missionsDemandees")}</span>
      {renforts.map((r) => (
        <div key={r.id} className={`renfort-carte is-recue${r.urgence === "immediat" ? " is-immediat" : ""}`}>
          <ul className="renfort-missions">
            {r.missions.map((m) => {
              const suite = SUITE[m.etat];
              return (
                <li key={m.id} className={`is-${m.etat}`}>
                  <span className="renfort-missions__texte">{m.texte}</span>
                  {fige || !suite ? (
                    <Badge tone={TON_MISSION[m.etat]}>{t(`dom.etatMission.${m.etat}`)}</Badge>
                  ) : (
                    <button
                      type="button"
                      className={`rc-btn rc-btn--small ${m.etat === "en_cours" ? "rc-btn--green" : "rc-btn--soft"}`}
                      disabled={pending === m.id}
                      onClick={async () => {
                        setPending(m.id);
                        try {
                          await onMaj(m, suite[0]);
                        } finally {
                          setPending(null);
                        }
                      }}
                    >
                      {t(suite[1])}
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
          {r.message && <p className="renfort-message">« {r.message} »</p>}
          <LieuRenfort renfort={r} signalement={signalement} />
        </div>
      ))}
    </div>
  );
}

/** Recharge l'écran toutes les 10 secondes tant que des renforts avancent (suivi en direct). */
export function useSuiviEnDirect(actif: boolean, recharger: () => void) {
  useEffect(() => {
    if (!actif) return;
    const minuteur = window.setInterval(recharger, 10_000);
    return () => window.clearInterval(minuteur);
  }, [actif, recharger]);
}
