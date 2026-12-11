// Renforts (OC-11) : la Protection civile choisit un ou plusieurs modules de l'intervention et leurs missions (des
// suggestions toutes prêtes, modifiables), le module répond, ses agents cochent, la Protection civile suit en direct
// et dit à la fin ce qui a été utile.
// L1 (décret 19-59, art. 32 et 39) : la demande du PCO passe d'abord par son PCF, qui la valide (elle part alors au
// module demandé) ou la refuse avec un motif prédéfini ; demandée par le PCF lui-même, elle part aussitôt.

import { useEffect, useState } from "react";
import { useI18n } from "../../application/i18n";
import { interventionActions, renfortActions, useOptionsRenfort, useRenfortsAValider } from "../../application/orsec";
import { errorMessage } from "../../application/useAsync";
import {
  ETATS_MISSION,
  ETATS_RENFORT,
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
  const zoom = zoomPour(rayon);
  return (
    <ProMap
      // Leaflet ne suit pas un changement de centre ou de zoom : la carte est refaite quand le rayon change d'échelle.
      key={`${lieu.join()}-${zoom}`}
      height={height}
      center={lieu}
      zoom={zoom}
      zones={rayon ? [{ id: "perimetre", pos: lieu, radius: rayon, color: MAP_COLORS.danger, label: `Périmètre : ${rayonTexte(rayon)}`, solid: true }] : []}
      points={[
        { id: "lieu", pos: lieu, color: MAP_COLORS.danger, label: "Lieu du signalement" },
        ...(rdv ? [{ id: "rdv", pos: rdv, color: MAP_COLORS.info, label: "Point de rendez-vous", size: 10 }] : []),
      ]}
      onPick={onPick}
    />
  );
}

const lieuDe = (s: SignalementResume): Point | null => (s.latitude !== null && s.longitude !== null ? [s.latitude, s.longitude] : null);

/** Périmètre, rendez-vous et carte d'une demande (module demandé et agents). */
export function LieuRenfort({ renfort: r, signalement: s }: { renfort: Renfort; signalement: SignalementResume }) {
  const [carte, setCarte] = useState(false);
  const lieu = lieuDe(s);
  const rdv: Point | null = r.rdv_lat !== null && r.rdv_lng !== null ? [r.rdv_lat, r.rdv_lng] : null;
  if (!r.perimetre_rayon_m && !rdv && !r.rdv_texte) return null;
  return (
    <div className="renfort-lieu">
      {r.perimetre_rayon_m && (
        <p>
          <strong>Périmètre :</strong> {rayonTexte(r.perimetre_rayon_m)} autour du lieu
        </p>
      )}
      {(rdv || r.rdv_texte) && (
        <p>
          <strong>Rendez-vous :</strong> {r.rdv_texte ?? "point posé sur la carte"}
        </p>
      )}
      {(lieu ?? rdv) && (
        <details className="pro-plus" onToggle={(e) => setCarte(e.currentTarget.open)}>
          <summary>Voir sur la carte</summary>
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
  return <Badge tone={urgence === "immediat" ? "danger" : "info"}>{URGENCES[urgence]}</Badge>;
}

export function MissionsListe({ missions, sansEtat = false }: { missions: MissionRenfort[]; sansEtat?: boolean }) {
  const { lang } = useI18n();
  return (
    <ul className="renfort-missions">
      {missions.map((m) => (
        <li key={m.id} className={`is-${m.etat}`}>
          <span className="renfort-missions__texte">{m.texte}</span>
          {!sansEtat && <Badge tone={TON_MISSION[m.etat]}>{ETATS_MISSION[m.etat]}</Badge>}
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
  const faites = r.missions.filter((m) => m.etat === "faite").length;
  const part = r.missions.length ? Math.round((faites / r.missions.length) * 100) : 0;
  return (
    <article className={`renfort-carte is-${r.etat}`}>
      <header>
        <strong>
          {r.module.numero}. {r.module.nom}
        </strong>
        <span className="op-inline">
          {r.urgence === "immediat" && (r.etat === "envoyee" || r.etat === "a_valider") && <UrgenceBadge urgence={r.urgence} />}
          <Badge tone={TON_RENFORT[r.etat]}>{ETATS_RENFORT[r.etat]}</Badge>
        </span>
      </header>
      {r.etat === "a_valider" && (
        <p className="pro-banner tone-warning is-compact">
          Demande soumise au PCF de votre module : elle part au module demandé dès qu'il la valide
          {r.relances_pcf ? ` (${r.relances_pcf} relance(s))` : ""}.
        </p>
      )}
      {r.etat === "rejetee" && (
        <p className="pro-banner tone-danger is-compact">
          <strong>Refusé par le PCF{r.valide_par ? ` (${r.valide_par.nom_complet})` : ""} :</strong> {r.motif_rejet}
        </p>
      )}
      {r.validation === "pcf" && r.valide_par && r.etat !== "rejetee" && (
        <p className="pro-sub">Validé par le PCF {r.valide_par.nom_complet}, puis transmis au module.</p>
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
          <strong>Impossible :</strong> {r.motif_refus}
        </p>
      )}
      {r.repondu_par && (
        <p className="pro-sub">
          Réponse de {r.repondu_par.nom_complet}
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
              aria-label={`Missions faites du module ${r.module.numero}`}>
              <i style={{ inlineSize: `${part}%` }} />
              <span>
                {faites} mission(s) faite(s) sur {r.missions.length}
              </span>
            </div>
          )}
          <MissionsListe missions={r.missions} sansEtat={r.etat !== "acceptee"} />
        </>
      )}
      {r.message && <p className="pro-sub">Message : {r.message}</p>}
    </article>
  );
}

/** Ce que la Protection civile demande, vu par le module demandé. */
export function RenfortDemande({ renfort: r, signalement }: { renfort: Renfort; signalement: SignalementResume }) {
  return (
    <section className={`renfort-carte is-recue${r.urgence === "immediat" ? " is-immediat" : ""}`} aria-label="Demande de renfort">
      <header>
        <strong>La Protection civile vous demande</strong>
        <UrgenceBadge urgence={r.urgence} />
      </header>
      <MissionsListe missions={r.missions} />
      {r.message && <p className="renfort-message">« {r.message} »</p>}
      <LieuRenfort renfort={r} signalement={signalement} />
      <p className="pro-sub">
        Demandé par {r.demandeur.nom_complet}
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
    <section className="renfort-module" aria-label={option.module.nom}>
      <h3>
        {option.module.numero}. {option.module.nom}
      </h3>
      <p className="pro-sub">Touchez pour choisir.</p>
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
            <em>{s.origine === "dpc" ? "DPC" : "Équipe"}</em>
          </button>
        ))}
      </div>
      {missions.length > 0 && (
        <>
          <p className="pro-field__label">À envoyer ({missions.length})</p>
          <ul className="renfort-envoi">
            {missions.map((m, index) => (
              <li key={m.code ?? `libre-${index}`}>
                <TexteDictable
                  rows={1}
                  aria-label={`Mission ${index + 1}`}
                  value={m.texte}
                  maxLength={300}
                  onChange={(texte) =>
                    onChange({ ...brouillon, missions: missions.map((x, i) => (i === index ? { ...x, texte } : x)) })
                  }
                />
                <button type="button" className="rc-btn rc-btn--soft rc-btn--small" aria-label="Retirer cette mission"
                  onClick={() => onChange({ ...brouillon, missions: missions.filter((_, i) => i !== index) })}>
                  Retirer
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      <div className="pro-inline-form">
        <TexteDictable
          rows={1}
          aria-label="Autre mission"
          placeholder="Autre mission…"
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
          Ajouter
        </button>
      </div>
      <details className="pro-plus">
        <summary>Ajouter un message pour ce module</summary>
        <PhrasesRapides groupe="messageRenfort" value={brouillon.message ?? ""} onChange={(message) => onChange({ ...brouillon, message })} maxLength={1000} />
        <TexteDictable rows={2} maxLength={1000} value={brouillon.message} onChange={(message) => onChange({ ...brouillon, message })} />
      </details>
    </section>
  );
}

function etatOption(o: OptionRenfort): string | null {
  if (!o.joignable) return "aucun responsable";
  if (o.derniere?.etat === "a_valider") return "validation du PCF attendue";
  if (o.derniere?.etat === "rejetee") return "refusé par le PCF";
  if (o.derniere?.etat === "envoyee") return "réponse attendue";
  if (o.derniere?.etat === "acceptee") return "déjà en renfort";
  if (o.derniere?.etat === "refusee") return "a refusé";
  return null;
}

export function DemanderRenforts({ intervention: i, onClose }: { intervention: Intervention; onClose: () => void }) {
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
  const parlePerimetre = choisis.some((o) => brouillons[o.module.id].missions.some((m) => m.texte.toLowerCase().includes("périmètre")));

  const basculer = (id: number) =>
    setBrouillons((b) => {
      const { [id]: retire, ...reste } = b;
      return retire ? reste : { ...b, [id]: { missions: [], message: "" } };
    });

  async function envoyer() {
    setErr(null);
    if (sansMission.length) {
      setErr(`Choisissez au moins une mission pour : ${sansMission.map((o) => o.module.nom).join(", ")}.`);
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
        aValider
          ? `Renforts demandés : ${choisis.length} module(s), ${total} mission(s). Ils partent dès que le PCF de votre module les valide.`
          : `Renforts demandés : ${choisis.length} module(s), ${total} mission(s).`,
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
      title={`Demander des renforts — ${i.reference}`}
      onClose={onClose}
      footer={
        <div className="rc-actions">
          <button type="button" className="rc-btn rc-btn--soft" onClick={onClose}>
            Annuler
          </button>
          <button
            type="button"
            className={`rc-btn ${urgence === "immediat" ? "rc-btn--danger" : "rc-btn--primary"}`}
            disabled={pending || choisis.length === 0}
            onClick={() => void envoyer()}
          >
            {choisis.length === 0 ? "Choisissez un module" : `Demander ${choisis.length} renfort(s)`}
          </button>
        </div>
      }
    >
      <div className="op-drawer">
        {options.error && <p className="pro-banner tone-danger is-compact">{options.error}</p>}
        {options.loading && !options.data && <p className="pro-sub">Chargement…</p>}
        {options.data && (
          <section>
            <h3 className="op-h3">1. Quels modules ?</h3>
            <p className="pro-sub">
              Seuls les modules prévus pour l'intervention « {options.data.type_libelle} » peuvent être demandés.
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
                      {o.module.nom}
                      {etat && <em>{etat}</em>}
                    </span>
                  </button>
                );
              })}
            </div>
          </section>
        )}

        {choisis.length > 0 && (
          <section>
            <h3 className="op-h3">2. Quelles missions ?</h3>
            <p className="pro-sub">
              DPC : rattachée à une mission du plan de la Protection civile de Béjaïa. Équipe : proposition à faire valider.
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
            <h3 className="op-h3">3. Urgence et lieu</h3>
            <div className="pro-segmented" role="group" aria-label="Urgence">
              {(Object.keys(URGENCES) as UrgenceRenfort[]).map((u) => (
                <button key={u} type="button" className={urgence === u ? "is-active" : ""} aria-pressed={urgence === u} onClick={() => setUrgence(u)}>
                  {URGENCES[u]}
                </button>
              ))}
            </div>
            {urgence === "immediat" && <p className="pro-sub">Les responsables demandés recevront l'alerte avec la sirène.</p>}
            {lieu ? (
              <>
                <p className="pro-field__label">Périmètre autour du lieu</p>
                <div className="pro-segmented" role="group" aria-label="Rayon du périmètre">
                  <button type="button" className={rayon === null ? "is-active" : ""} aria-pressed={rayon === null} onClick={() => setRayon(null)}>
                    Aucun
                  </button>
                  {RAYONS.map((r) => (
                    <button key={r} type="button" className={rayon === r ? "is-active" : ""} aria-pressed={rayon === r} onClick={() => setRayon(r)}>
                      {rayonTexte(r)}
                    </button>
                  ))}
                </div>
                {parlePerimetre && rayon === null && (
                  <p className="pro-banner tone-warning is-compact">Une mission parle du périmètre : choisissez son rayon.</p>
                )}
                <p className="pro-sub">Touchez la carte pour poser un point de rendez-vous (facultatif).</p>
                <CarteRenfort lieu={lieu} rayon={rayon} rdv={rdv} height={260} onPick={(p) => setRdv([p[0], p[1]])} />
                {rdv && (
                  <button type="button" className="rc-btn rc-btn--soft rc-btn--small" onClick={() => setRdv(null)}>
                    Retirer le point de rendez-vous
                  </button>
                )}
              </>
            ) : (
              <p className="pro-sub">Ce signalement n'a pas de position : indiquez l'endroit ci-dessous.</p>
            )}
            <Field label="Rendez-vous, en mots (facultatif)">
              <TexteDictable rows={1} value={rdvTexte} maxLength={200} placeholder="Entrée de la piste, carrefour…" onChange={setRdvTexte} />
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
            <strong>{t("ren.module", { n: r.module.numero, nom: r.module.nom })}</strong>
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
      notify(`${i.reference} clôturée`);
      onClose();
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={`Clôturer ${i.reference}`}
      onClose={onClose}
      footer={
        <div className="rc-actions">
          <button type="button" className="rc-btn rc-btn--soft" onClick={onClose}>
            Annuler
          </button>
          <button type="button" className="rc-btn rc-btn--primary" disabled={pending} onClick={() => void cloturer()}>
            Situation maîtrisée : clôturer
          </button>
        </div>
      }
    >
      <div className="op-drawer">
        <p>Quelles missions ont été utiles ? C'est facultatif, mais ces réponses serviront à proposer de meilleures suggestions.</p>
        {acceptes.map((r) => (
          <section key={r.id}>
            <h3 className="op-h3">
              {r.module.numero}. {r.module.nom}
            </h3>
            <ul className="renfort-avis">
              {r.missions.map((m) => (
                <li key={m.id}>
                  <span>{m.texte}</span>
                  <span className="pro-segmented" role="group" aria-label={m.texte}>
                    <button type="button" className={avis[m.id] === true ? "is-active" : ""} aria-pressed={avis[m.id] === true}
                      onClick={() => setAvis((a) => ({ ...a, [m.id]: true }))}>
                      Utile
                    </button>
                    <button type="button" className={avis[m.id] === false ? "is-active" : ""} aria-pressed={avis[m.id] === false}
                      onClick={() => setAvis((a) => ({ ...a, [m.id]: false }))}>
                      Pas utile
                    </button>
                  </span>
                </li>
              ))}
            </ul>
          </section>
        ))}
        <Field label="Commentaire (facultatif)" wide>
          <PhrasesRapides groupe="avisRenfort" value={commentaire} onChange={setCommentaire} maxLength={2000} />
          <TexteDictable rows={3} maxLength={2000} value={commentaire} onChange={setCommentaire} />
        </Field>
        {err && <p className="pro-banner tone-danger is-compact">{err}</p>}
      </div>
    </Drawer>
  );
}

/* ---------------------------------------------------------------- agent envoyé en renfort */

const SUITE: Partial<Record<EtatMission, [Exclude<EtatMission, "a_faire">, string]>> = {
  a_faire: ["en_cours", "Je commence"],
  en_cours: ["faite", "C'est fait"],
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
  const [pending, setPending] = useState<number | null>(null);
  if (renforts.length === 0) return null;
  return (
    <div className="renfort-agent">
      <span className="pro-field__label">Missions demandées par la Protection civile</span>
      {renforts.map((r) => (
        <div key={r.id} className={`renfort-carte is-recue${r.urgence === "immediat" ? " is-immediat" : ""}`}>
          <ul className="renfort-missions">
            {r.missions.map((m) => {
              const suite = SUITE[m.etat];
              return (
                <li key={m.id} className={`is-${m.etat}`}>
                  <span className="renfort-missions__texte">{m.texte}</span>
                  {fige || !suite ? (
                    <Badge tone={TON_MISSION[m.etat]}>{ETATS_MISSION[m.etat]}</Badge>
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
                      {suite[1]}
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
