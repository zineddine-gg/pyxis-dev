// Suite 11, tâche 84 : fenêtre large en 3 étapes « ① Plan → ② Zone → ③ Prévenus », un seul bouton à la fin.
// Sert à accepter une demande de déclenchement (avec ou sans évacuation selon le type) et à décider une évacuation
// pendant le plan (étapes ② et ③ seulement). Règles inchangées : l'autorité seule décide ; la zone est proposée par
// l'IA ou par les règles (coupée en exercice) et reste à confirmer ; aucune gravité ni aucun motif choisis d'avance.
// Règle du 19/12 : les modules ne se choisissent jamais ; tous les modules mobilisés sont prévenus (lecture seule).
// 20/12 : sert aussi au déclenchement direct par le P/APC ou le wali (sans demande) : le type se choisit à l'étape ①
// (aucun pré-choisi), le motif y est obligatoire, et la zone est proposée autour du centre du territoire.

import { useState, type ReactNode } from "react";
import { cleSource, usePropositionZone, type SourceZone } from "../../application/evacuations";
import { useI18n } from "../../application/i18n";
import { errorMessage } from "../../application/useAsync";
import {
  CONSIGNES_EVACUATION,
  MOTIFS_EVACUATION,
  PRECISION_MAX,
  RAYONS_PROPOSES,
  RAYON_MAX,
  RAYON_MIN,
  communesChoisissables,
  precisionValide,
  rayonValide,
  type ConsigneEvacuation,
  type EvacuationIn,
  type ListesEvacuation,
  type ModuleOption,
  type MotifEvacuation,
  type OrigineZone,
  type PropositionZone,
} from "../../domain/evacuation";
import type { Coords } from "../../domain/geo";
import { GRAVITES_PLAN, type GravitePlan } from "../../domain/orsec";
import PhrasesRapides from "../components/PhrasesRapides";
import TexteDictable from "../components/TexteDictable";
import { MAP_COLORS } from "../couleurs";
import { Chips, Drawer, Field, Legend, ProMap, RaisonBouton, type MapPoint, type MapZone } from "./ui";
import { useSpace } from "./space";
import { useToast } from "./useToast";
import "./fenetreDecision.css";

type Mode = "referentiel" | "cercle";
type Etape = "plan" | "zone" | "prevenus";
type EtatProposition = "attente" | "gardee" | "modifiee" | "refusee";
const CATEGORIES_EQUIPEMENTS = ["sante", "education", "secours", "securite", "sport_culture", "administration"];
const RAYON_SANS_PROPOSITION = "500";

/* ---------------------------------------------------------------- saisie de la zone (étape ②) */

function useSaisieZone(listes: ListesEvacuation | null, source: SourceZone | null) {
  const propose = usePropositionZone(source);
  const p = propose.data ?? null;
  const zones = listes?.zones ?? [];
  const [etat, setEtat] = useState<EtatProposition>("attente");
  const [mode, setMode] = useState<Mode>(zones.length > 0 ? "referentiel" : "cercle");
  const [zoneId, setZoneId] = useState<number | null>(null);
  const [centre, setCentre] = useState<Coords | null>(null);
  const [rayon, setRayon] = useState(RAYON_SANS_PROPOSITION);
  const [communeId, setCommuneId] = useState<number | null>(null);
  const [motif, setMotif] = useState<MotifEvacuation | "">("");
  const [precision, setPrecision] = useState("");
  const [consignes, setConsignes] = useState<ConsigneEvacuation[]>([]);
  const [consignePrecision, setConsignePrecision] = useState("");
  // 20/12 : autre type choisi au déclenchement direct : la zone saisie pour l'ancien type est oubliée, et la
  // proposition du nouveau type sera placée à son arrivée.
  const cle = cleSource(source);
  const [cleVue, setCleVue] = useState(cle);
  if (cle !== cleVue) {
    setCleVue(cle);
    setEtat("attente");
    setMode(zones.length > 0 ? "referentiel" : "cercle");
    setZoneId(null);
    setCentre(null);
    setRayon(RAYON_SANS_PROPOSITION);
    setCommuneId(null);
    setMotif("");
    setPrecision("");
    setConsignes([]);
    setConsignePrecision("");
  }

  function appliquer(z: PropositionZone) {
    if (z.mode === "zone" && z.zone_id !== null && zones.some((o) => o.id === z.zone_id)) {
      setMode("referentiel");
      setZoneId(z.zone_id);
    } else if (z.latitude !== null && z.longitude !== null) {
      setMode("cercle");
      setCentre([z.latitude, z.longitude]);
      if (z.rayon_m !== null) setRayon(String(z.rayon_m));
    }
  }
  // La proposition place la zone une seule fois, à son arrivée (jamais le motif : décision 7 du 19/12).
  if (p && etat === "attente") {
    appliquer(p);
    setEtat("gardee");
  }

  const garder = () => {
    if (!p) return;
    appliquer(p);
    setEtat("gardee");
  };
  const modifier = () => setEtat("modifiee");
  const refuser = () => {
    setEtat("refusee");
    setZoneId(null);
    setCentre(null);
    setRayon(RAYON_SANS_PROPOSITION);
    setMode(zones.length > 0 ? "referentiel" : "cercle");
  };

  /** Origine envoyée : gardée telle quelle, modifiée, refusée, ou tracée sans proposition. */
  function origine(): OrigineZone {
    if (!p) return "manuelle";
    if (etat === "refusee") return p.origine === "ia" ? "ia_refusee" : "regles_refusee";
    const memeZone =
      p.mode === "zone"
        ? mode === "referentiel" && zoneId === p.zone_id
        : mode === "cercle" && centre !== null && centre[0] === p.latitude && centre[1] === p.longitude && Number(rayon) === p.rayon_m;
    return `${p.origine}_${memeZone ? "gardee" : "modifiee"}` as OrigineZone;
  }

  const zoneChoisie = mode === "referentiel" ? (zones.find((z) => z.id === zoneId) ?? null) : null;
  const choixCommunes = listes ? communesChoisissables(listes, zoneChoisie) : [];
  const communeEnvoyee = communeId !== null && choixCommunes.some((c) => c.id === communeId) ? communeId : null;

  /** Ce qui manque à l'étape ②, en clé de texte (null : rien). */
  function manque(): { cle: string; vars?: Record<string, string | number> } | null {
    if (mode === "referentiel" && zoneId === null) return { cle: "s11.fd.manque.zone" };
    if (mode === "cercle" && !centre) return { cle: "s11.fd.manque.zone" };
    if (mode === "cercle" && !rayonValide(rayon)) return { cle: "s11.fd.manque.rayon", vars: { min: RAYON_MIN, max: RAYON_MAX } };
    if (!motif) return { cle: "s11.fd.manque.motif" };
    if (!precisionValide(motif, precision) || consignePrecision.trim().length > PRECISION_MAX)
      return { cle: "s11.fd.manque.precision", vars: { max: PRECISION_MAX } };
    return null;
  }

  function donnees(niveau: string): EvacuationIn {
    return {
      ...(mode === "referentiel"
        ? { zone_id: zoneId }
        : { latitude: centre?.[0] ?? null, longitude: centre?.[1] ?? null, rayon_m: Number(rayon) }),
      commune_id: niveau === "wilaya" ? communeEnvoyee : null,
      motif_code: motif as MotifEvacuation,
      precision: precision.trim(),
      consignes,
      consigne_precision: consignePrecision.trim(),
      zone_origine: origine(),
      zone_raison: p ? p.raison : "",
    };
  }

  return {
    propose, p, etat, garder, modifier, refuser, mode, setMode, zoneId, setZoneId, centre, setCentre, rayon, setRayon,
    zoneChoisie, choixCommunes, communeEnvoyee, setCommuneId, motif, setMotif, precision, setPrecision, consignes,
    setConsignes, consignePrecision, setConsignePrecision, manque, donnees,
  };
}

type SaisieZone = ReturnType<typeof useSaisieZone>;

/** Résumé de la proposition en puces, à droite de la carte. */
function ResumeProposition({ p }: { p: PropositionZone }) {
  const { t, lang } = useI18n();
  const raison = lang === "ar" && p.raison_ar ? p.raison_ar : p.raison;
  const aleas = p.thinkhazard ? Object.keys(p.thinkhazard.aleas).map((a) => t(`zp.alea.${a}`)).join(", ") : "";
  const manquantes = [...p.donnees_manquantes.map((m) => t(`zp.manque.${m}`)), ...p.donnees_manquantes_ia];
  const equipements = p.faits_ons.equipements ?? {};
  return (
    <div className="fd-resume">
      <strong>{t(`s11.fd.proposee.${p.origine}`)}</strong>
      <ul className="fd-puces">
        {p.mode === "zone" ? (
          <li>{t("s11.fd.resume.zone", { z: p.zone_libelle })}</li>
        ) : (
          p.rayon_m != null && <li>{t("s11.fd.resume.rayon", { r: p.rayon_m })}</li>
        )}
        {p.thinkhazard?.niveau && (
          <li>
            {t("zp.niveau", { niveau: t(`zp.niveau.${p.thinkhazard.niveau}`) })}
            {aleas && ` (${aleas})`}
            <small className="fd-petit">
              {t("s11.zone.niveauWilaya", { division: p.thinkhazard.division })}
            </small>
          </li>
        )}
        {p.faits_ons.couvert && !!p.faits_ons.constructions && <li>{t("s11.fd.resume.constructions", { n: p.faits_ons.constructions })}</li>}
        {CATEGORIES_EQUIPEMENTS.filter((c) => (equipements[c] ?? 0) > 0).map((c) => (
          <li key={c}>{t(`s11.eq.${c}.${equipements[c] > 1 ? "plus" : "un"}`, { n: equipements[c] })}</li>
        ))}
      </ul>
      <p className="fd-confirmer">{t("s11.fd.aConfirmer")}</p>
      {manquantes.length > 0 && (
        <details className="pro-plus">
          <summary>
            {t("zp.manquantes")} ({manquantes.length})
          </summary>
          <ul className="pro-list">
            {manquantes.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </details>
      )}
      <details className="pro-plus">
        <summary>{t("s11.fd.resume.raison")}</summary>
        <p dir={lang === "ar" && !p.raison_ar ? "ltr" : undefined}>{raison}</p>
      </details>
    </div>
  );
}

function EtapeZone({ s, listes, niveau, exercice, avecProposition }: { s: SaisieZone; listes: ListesEvacuation; niveau: string; exercice: boolean; avecProposition: boolean }) {
  const { t } = useI18n();
  const p = s.p;
  // Sans proposition (exercice, IA et règles indisponibles) ou après « Modifier » / « Refuser » : tracé libre.
  const traceLibre = !p || s.etat === "modifiee" || s.etat === "refusee";

  const cercles: MapZone[] = [];
  const points: MapPoint[] = [];
  if (s.mode === "referentiel") {
    for (const z of listes.zones) {
      const choisie = z.id === s.zoneId;
      if (!traceLibre && !choisie) continue;
      const couleur = choisie ? MAP_COLORS.danger : MAP_COLORS.neutral;
      const onClick = traceLibre ? () => s.setZoneId(z.id) : undefined;
      if (z.latitude !== null && z.longitude !== null && z.rayon_m) {
        cercles.push({ id: `z-${z.id}`, pos: [z.latitude, z.longitude], radius: z.rayon_m, color: couleur, label: z.libelle, sub: z.territoire, solid: choisie, onClick, direct: !!onClick });
      } else if (z.territoire_latitude !== null && z.territoire_longitude !== null) {
        points.push({ id: `z-${z.id}`, pos: [z.territoire_latitude, z.territoire_longitude], color: couleur, label: z.libelle, sub: z.territoire, size: 8, onClick, direct: !!onClick });
      }
    }
  } else if (s.centre) {
    const r = Number(s.rayon);
    if (rayonValide(s.rayon)) cercles.push({ id: "cercle", pos: s.centre, radius: r, color: MAP_COLORS.danger, label: t("ev.zone.circle", { r }), solid: true });
    points.push({ id: "centre", pos: s.centre, color: MAP_COLORS.info, label: t("ev.legend.newCenter") });
  }
  const zone = s.zoneChoisie;
  const centreCarte: Coords | undefined =
    s.centre ??
    (zone && zone.latitude !== null && zone.longitude !== null
      ? [zone.latitude, zone.longitude]
      : listes.centre_latitude !== null && listes.centre_longitude !== null
        ? [listes.centre_latitude, listes.centre_longitude]
        : undefined);
  // Zoom selon le rayon : un cercle de 10 km se voit en entier.
  const r = Number(s.rayon) || 500;
  const zoom = s.centre ? (r >= 8000 ? 11 : r >= 3000 ? 12 : r >= 1200 ? 13 : 14) : zone ? 14 : niveau === "wilaya" ? 9 : 12;

  return (
    <div className="fd-etape">
      {exercice && <p className="pro-callout tone-neutral">{t("zp.exercice")}</p>}
      {avecProposition && s.propose.loading && !p && <p className="pro-sub" role="status">{t("zp.chargement")}</p>}
      {avecProposition && s.propose.error && <p className="pro-sub">{t("zp.indisponible")}</p>}
      <div className="fd-zone">
        <div className="fd-zone__carte">
          {traceLibre && <p className="pro-sub">{t(p ? `s11.fd.etat.${s.etat}` : "s11.fd.sansProposition")}</p>}
          <Legend items={[{ color: MAP_COLORS.danger, label: t("ev.legend.zone") }]} />
          <ProMap
            key={`${s.mode}-${s.zoneId ?? ""}-${traceLibre ? "libre" : "fixe"}`}
            points={points}
            zones={cercles}
            height={380}
            center={centreCarte}
            zoom={zoom}
            onPick={traceLibre && s.mode === "cercle" ? s.setCentre : undefined}
          />
        </div>
        <div className="fd-zone__cote">
          {p && <ResumeProposition p={p} />}
          {p && (
            <div className="fd-boutons" role="group" aria-label={t("s11.fd.etape.zone")}>
              <button type="button" className={`rc-btn ${s.etat === "gardee" ? "rc-btn--primary" : "rc-btn--soft"}`} aria-pressed={s.etat === "gardee"} onClick={s.garder}>
                {t("s11.fd.garder")}
              </button>
              <button type="button" className={`rc-btn ${s.etat === "modifiee" ? "rc-btn--primary" : "rc-btn--soft"}`} aria-pressed={s.etat === "modifiee"} onClick={s.modifier}>
                {t("s11.fd.modifier")}
              </button>
              <button type="button" className={`rc-btn ${s.etat === "refusee" ? "rc-btn--primary" : "rc-btn--ghost"}`} aria-pressed={s.etat === "refusee"} onClick={s.refuser}>
                {t("s11.fd.refuser")}
              </button>
            </div>
          )}
          {p && s.etat === "gardee" && <p className="pro-sub">{t("s11.fd.etat.gardee")}</p>}
          {traceLibre && (
            <>
              <Field label={t("ev.form.mode")}>
                <Chips<Mode>
                  label={t("ev.form.mode")}
                  value={s.mode}
                  onChange={s.setMode}
                  options={(["cercle", "referentiel"] as Mode[]).map((m) => ({ value: m, label: t(`ev.form.mode.${m}`) }))}
                />
              </Field>
              {s.mode === "referentiel" &&
                (listes.zones.length === 0 ? (
                  <p className="pro-sub">{t("ev.form.zonesNone")}</p>
                ) : (
                  <Field label={t("ev.form.zone")}>
                    <select className="pro-input" value={s.zoneId ?? ""} onChange={(ev) => s.setZoneId(ev.target.value ? Number(ev.target.value) : null)}>
                      <option value="">{t("ev.form.zoneChoose")}</option>
                      {listes.zones.map((z) => (
                        <option key={z.id} value={z.id}>
                          {z.libelle} · {z.territoire}
                        </option>
                      ))}
                    </select>
                  </Field>
                ))}
              {s.mode === "cercle" && (
                <Field label={t("ev.form.radius")} hint={t("ev.form.radiusHint", { min: RAYON_MIN, max: RAYON_MAX })}>
                  <input className="pro-input" type="number" min={RAYON_MIN} max={RAYON_MAX} step={50} value={s.rayon} onChange={(ev) => s.setRayon(ev.target.value)} />
                  <span className="renfort-suggestions">
                    {RAYONS_PROPOSES.map((v) => (
                      <button key={v} type="button" className={s.rayon === String(v) ? "is-active" : ""} aria-pressed={s.rayon === String(v)} onClick={() => s.setRayon(String(v))}>
                        {v} m
                      </button>
                    ))}
                  </span>
                </Field>
              )}
            </>
          )}
          {niveau === "wilaya" && s.zoneChoisie?.territoire_type === "commune" && (
            <p className="pro-sub">{t("ev.form.communeOfZone", { c: s.zoneChoisie.territoire })}</p>
          )}
          {niveau === "wilaya" && s.zoneChoisie?.territoire_type !== "commune" && (
            <Field label={t("ev.form.commune")}>
              <select className="pro-input" value={s.communeEnvoyee ?? ""} onChange={(ev) => s.setCommuneId(ev.target.value ? Number(ev.target.value) : null)}>
                <option value="">{t("ev.form.communeAuto")}</option>
                {s.choixCommunes.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nom}
                  </option>
                ))}
              </select>
            </Field>
          )}
        </div>
      </div>
      <Field label={t("ev.form.motif")} wide>
        <Chips<MotifEvacuation | "">
          label={t("ev.form.motif")}
          value={s.motif}
          onChange={s.setMotif}
          options={MOTIFS_EVACUATION.map((m) => ({ value: m, label: t(`ev.motif.${m}`) }))}
        />
      </Field>
      <Field label={t("ev.form.precision")} hint={t("ev.form.precisionHint", { max: PRECISION_MAX })} wide>
        <PhrasesRapides groupe="precisionEvacuation" value={s.precision} onChange={s.setPrecision} maxLength={PRECISION_MAX} />
        <TexteDictable rows={2} maxLength={PRECISION_MAX} value={s.precision} onChange={s.setPrecision} />
      </Field>
      <ConsignesACocher value={s.consignes} onChange={s.setConsignes} />
      <Field label={t("ev.form.consignePrecision")} hint={t("ev.form.precisionHint", { max: PRECISION_MAX })} wide>
        <TexteDictable rows={2} maxLength={PRECISION_MAX} value={s.consignePrecision} onChange={s.setConsignePrecision} />
      </Field>
    </div>
  );
}

/* ---------------------------------------------------------------- consignes (pastilles à cocher) */

export function ConsignesACocher({ value, onChange }: { value: ConsigneEvacuation[]; onChange: (v: ConsigneEvacuation[]) => void }) {
  const { t } = useI18n();
  const basculer = (c: ConsigneEvacuation) => onChange(value.includes(c) ? value.filter((x) => x !== c) : [...value, c]);
  return (
    <fieldset className="pro-fieldset is-wide">
      <legend className="pro-field__label">{t("ev.form.consignes")}</legend>
      <div className="pro-choice-grid">
        {CONSIGNES_EVACUATION.map((c) => (
          <label key={c} className={`pro-choice${value.includes(c) ? " is-active" : ""}`}>
            <input type="checkbox" checked={value.includes(c)} onChange={() => basculer(c)} />
            <span>{t(`ev.consigne.${c}`)}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/* ---------------------------------------------------------------- modules prévenus (lecture seule) */

export function ModulesPrevenus({ modules, evacuation = true }: { modules: Pick<ModuleOption, "numero" | "nom" | "nom_arabe">[]; evacuation?: boolean }) {
  const { t, lang } = useI18n();
  return (
    <section className="fd-prevenus" aria-label={t("s11.fd.prevenus.titre")}>
      <strong>{t("s11.fd.prevenus.titre")}</strong>
      <p className="pro-sub">{t(evacuation ? "s11.fd.prevenus.lead" : "s11.fd.prevenus.sansEvacuation")}</p>
      <ul className="fd-modules">
        {modules.map((m) => (
          <li key={m.numero}>
            <span className="fd-modules__num">{m.numero}</span> {lang === "ar" && m.nom_arabe ? m.nom_arabe : m.nom}
          </li>
        ))}
      </ul>
    </section>
  );
}

/* ---------------------------------------------------------------- fenêtre */

/** Motif du déclenchement direct : 5 caractères au moins, comme le serveur (`exiger_motif`). */
export const MOTIF_MIN = 5;

export type ChoixType = {
  options: { code: string; libelle: string; dejaActif: boolean }[];
  value: string;
  onChange: (code: string) => void;
};

/** Types de catastrophe en pastilles ; un type déjà actif (plan réel en cours sur le territoire) est grisé. */
function PastillesTypes({ choix }: { choix: ChoixType }) {
  const { t } = useI18n();
  const space = useSpace();
  return (
    <div className={`${space}-tabs fd-types`} role="group" aria-label={t("dps.type")}>
      {choix.options.map((o) => (
        <button
          key={o.code}
          type="button"
          className={`${space}-tab${o.code === choix.value ? " is-active" : ""}`}
          aria-pressed={o.code === choix.value}
          disabled={o.dejaActif}
          title={o.dejaActif ? t("dps.dejaActif") : undefined}
          onClick={() => choix.onChange(o.code)}
        >
          {o.code} · {o.libelle}
          {o.dejaActif && <small> ({t("dps.dejaActifCourt")})</small>}
        </button>
      ))}
    </div>
  );
}

type FenetreProps = {
  titre: string;
  onClose: () => void;
  /** Texte ou blocs affichés au-dessus des étapes (conseils de l'IA…). */
  avant?: ReactNode;
  /** Listes de l'évacuation (zones, communes, modules) ; null tant qu'elles se chargent. */
  listes: ListesEvacuation | null;
  listesErreur?: string | null;
  niveau: string;
  exercice: boolean;
  /** Proposition de zone : demande acceptée, plan ou type du déclenchement direct ; null en exercice (IA d'aide
   * muette, lot 1). */
  source: SourceZone | null;
  /** Étape ① (gravité et motif du déclenchement) : pour accepter une demande, ou déclencher directement (sans
   * demande : `motifDemande` vide, motif alors obligatoire). */
  declenchement?: { typeLibelle: string; territoire: string; motifDemande: string } | null;
  /** 20/12 : déclenchement direct : le type se choisit à l'étape ① (aucun pré-choisi ; types déjà actifs grisés). */
  choixType?: ChoixType | null;
  /** Étape ② : évacuation à décider (obligatoire au déclenchement pour C1, C2, C4, C5, C6, C9, et pendant le plan). */
  avecEvacuation: boolean;
  /** Envoie la décision ; renvoie le message à afficher. Une erreur reste affichée sous le bouton. */
  onEnvoyer: (donnees: { gravite?: GravitePlan; motif: string; evacuation: EvacuationIn | null }) => Promise<string>;
};

export function FenetreDecision({ titre, onClose, avant, listes, listesErreur, niveau, exercice, source, declenchement = null, choixType = null, avecEvacuation, onEnvoyer }: FenetreProps) {
  const { t, lang } = useI18n();
  const { notify } = useToast();
  const etapes: Etape[] = [...(declenchement ? (["plan"] as Etape[]) : []), ...(avecEvacuation ? (["zone"] as Etape[]) : []), "prevenus"];
  const [etape, setEtape] = useState<Etape>(etapes[0]);
  const [gravite, setGravite] = useState<GravitePlan | "">("");
  const [motif, setMotif] = useState("");
  const s = useSaisieZone(avecEvacuation ? listes : null, avecEvacuation ? source : null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  // Ce qui manque, par étape : la raison est écrite sous le bouton et l'étape est mise en évidence.
  const manques: Partial<Record<Etape, { cle: string; vars?: Record<string, string | number> }>> = {};
  // Sans demande (déclenchement direct), le motif du plan n'a rien à reprendre : il est obligatoire.
  const sansDemande = !!declenchement && !declenchement.motifDemande;
  if (choixType && !choixType.value) manques.plan = { cle: "dps.manque.type" };
  else if (declenchement && !gravite) manques.plan = { cle: "s11.fd.manque.gravite" };
  else if (sansDemande && motif.trim().length < MOTIF_MIN) manques.plan = { cle: "dps.manque.motif", vars: { n: MOTIF_MIN } };
  if (avecEvacuation) {
    const m = listes ? s.manque() : { cle: "s11.fd.manque.options" };
    if (m) manques.zone = m;
  }
  const premierManque = etapes.find((e) => manques[e]);
  const index = etapes.indexOf(etape);

  async function envoyer() {
    if (premierManque) {
      setEtape(premierManque);
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      const message = await onEnvoyer({
        gravite: gravite || undefined,
        motif: motif.trim(),
        evacuation: avecEvacuation ? s.donnees(niveau) : null,
      });
      notify(message);
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  const modules = listes?.modules ?? [];
  const pied = (
    <div className="fd-pied">
      {index > 0 ? (
        <button type="button" className="rc-btn rc-btn--ghost" onClick={() => setEtape(etapes[index - 1])}>
          {t("s11.fd.retour")}
        </button>
      ) : (
        <button type="button" className="rc-btn rc-btn--ghost" onClick={onClose}>
          {t("s11.fd.annuler")}
        </button>
      )}
      {etape !== "prevenus" ? (
        <button type="button" className="rc-btn rc-btn--primary" onClick={() => setEtape(etapes[index + 1])}>
          {t("s11.fd.suivant")}
        </button>
      ) : (
        <div className="fd-envoi">
          <button type="button" className="rc-btn rc-btn--danger" disabled={pending || !!premierManque} onClick={envoyer}>
            {pending ? t("s11.fd.envoi") : t(declenchement ? "s11.fd.declencher" : "s11.fd.evacuer")}
          </button>
          {premierManque && <RaisonBouton texte={t(manques[premierManque]!.cle, manques[premierManque]!.vars)} />}
        </div>
      )}
    </div>
  );

  const zone = s.zoneChoisie;
  return (
    <Drawer title={titre} onClose={onClose} footer={pied} large>
      <div className="fd-fenetre">
        {avant}
        <ol className="pro-stepper fd-etapes" aria-label={t("s11.fd.etapes")}>
          {etapes.map((e, i) => (
            <li key={e} className={[i < index ? "is-done" : i === index ? "is-current" : "", manques[e] && i !== index ? "is-manque" : ""].join(" ").trim()}>
              <button type="button" className="fd-etapes__bouton" aria-current={i === index ? "step" : undefined} onClick={() => setEtape(e)}>
                <span className="pro-stepper__dot">{i + 1}</span>
                <span className="pro-stepper__label">
                  {t(`s11.fd.etape.${e}`)}
                  {manques[e] && <span className="fd-sr"> ({t("s11.fd.etapeManque")})</span>}
                </span>
              </button>
            </li>
          ))}
        </ol>
        {listesErreur && <p className="pro-banner tone-danger is-compact">{listesErreur}</p>}

        {etape === "plan" && declenchement && (
          <div className="fd-etape">
            {choixType && (
              <Field label={t("dps.type")} hint={t("dps.typeHint")} wide>
                <PastillesTypes choix={choixType} />
              </Field>
            )}
            {avecEvacuation && <p className="pro-callout tone-info">{t("s11.fd.zoneObligatoire")}</p>}
            <Field label={t("s11.fd.gravite")} hint={t("s11.fd.graviteHint")} wide>
              <Chips<GravitePlan | ""> label={t("s11.fd.gravite")} value={gravite} onChange={setGravite} options={GRAVITES_PLAN.map((g) => ({ value: g, label: t(`grav.${g}`) }))} />
            </Field>
            <Field label={t("s11.fd.motif")} hint={sansDemande ? t("dps.motifHint", { n: MOTIF_MIN }) : t("s11.fd.motifHint", { m: declenchement.motifDemande })} wide>
              <PhrasesRapides groupe="declenchement" value={motif} onChange={setMotif} maxLength={1000} />
              <TexteDictable rows={2} maxLength={1000} value={motif} onChange={setMotif} />
            </Field>
          </div>
        )}

        {etape === "zone" && avecEvacuation && listes && (
          <EtapeZone s={s} listes={listes} niveau={niveau} exercice={exercice} avecProposition={source !== null} />
        )}

        {etape === "prevenus" && (
          <div className="fd-etape">
            {choixType && !choixType.value ? (
              <p className="pro-sub">{t("dps.prevenus.choisirType")}</p>
            ) : (
              <ModulesPrevenus modules={modules} evacuation={avecEvacuation} />
            )}
            <section className="fd-recap" aria-label={t("s11.fd.recap.titre")}>
              <strong>{t("s11.fd.recap.titre")}</strong>
              <dl className="rc-facts">
                {declenchement && (
                  <>
                    <dt>{t("s11.fd.recap.type")}</dt>
                    <dd>{declenchement.typeLibelle}</dd>
                    <dt>{t("s11.fd.recap.territoire")}</dt>
                    <dd>{declenchement.territoire}</dd>
                    <dt>{t("s11.fd.recap.gravite")}</dt>
                    <dd className={!gravite ? "fd-vide" : undefined}>{gravite ? t(`grav.${gravite}`) : "—"}</dd>
                    <dt>{t("s11.fd.recap.motifPlan")}</dt>
                    {sansDemande ? (
                      <dd className={motif.trim().length < MOTIF_MIN ? "fd-vide" : undefined}>{motif.trim() || "—"}</dd>
                    ) : (
                      <dd>{motif.trim() || `${declenchement.motifDemande} (${t("s11.fd.recap.motifRepris")})`}</dd>
                    )}
                  </>
                )}
                {avecEvacuation && (
                  <>
                    <dt>{t("s11.fd.recap.zone")}</dt>
                    <dd className={manques.zone ? "fd-vide" : undefined}>
                      {s.mode === "referentiel" ? (zone?.libelle ?? "—") : s.centre ? t("s11.fd.recap.cercle") : "—"}
                    </dd>
                    <dt>{t("s11.fd.recap.rayon")}</dt>
                    <dd>{s.mode === "referentiel" ? (zone?.rayon_m ? `${zone.rayon_m} m` : "—") : `${s.rayon} m`}</dd>
                    <dt>{t("s11.fd.recap.motifEvacuation")}</dt>
                    <dd className={!s.motif ? "fd-vide" : undefined}>{s.motif ? t(`ev.motif.${s.motif}`) : "—"}</dd>
                    <dt>{t("s11.fd.recap.consignes")}</dt>
                    <dd>{s.consignes.length ? s.consignes.map((c) => t(`ev.consigne.${c}`)).join(lang === "ar" ? "، " : ", ") : t("s11.fd.recap.aucune")}</dd>
                  </>
                )}
              </dl>
              {declenchement && !avecEvacuation && <p className="pro-sub">{t("s11.fd.recap.sansEvacuation")}</p>}
            </section>
            {erreur && (
              <p className="pro-banner tone-danger is-compact" role="alert">
                {erreur}
              </p>
            )}
          </div>
        )}
      </div>
    </Drawer>
  );
}
