// Suite 9, tâche 67a : outils métier des modules dans le suivi du plan. Chaque outil est un choix de l'application, à
// écrire dans un futur OC ; les champs sont vides et remplis par le module, aucune donnée n'est inventée.
// - Module 4 : communiqué à partir d'un modèle (champs remplis), validé par l'autorité avant l'envoi aux citoyens
//   (dans l'application, et par SMS si demandé et si la passerelle est réglée) ; démenti d'une rumeur.
// - Modules 2 et 8 : état d'un axe tracé sur la carte (fermé, dévié, dégagé), avec la consigne au citoyen.
// - Module 12 : rotations de transport vers un site ouvert.
// - Module 7 : sites placés sur la carte, évacuations décidées orientées vers un site ouvert.
// Seul le module concerné écrit ; l'autorité et la Protection civile lisent. Le serveur reste juge des droits.

import { useState } from "react";
import { useAuth } from "../../application/auth/useAuth";
import { useEvacuationsDuPlan } from "../../application/evacuations";
import { hebergementActions, useHebergementPlan } from "../../application/hebergement";
import { useI18n } from "../../application/i18n";
import {
  outilsActions,
  useAxes,
  useCommuniques,
  useDroitsOutils,
  useLiensEvacuation,
  useRotations,
} from "../../application/outilsMetier";
import { errorMessage } from "../../application/useAsync";
import type { Plan } from "../../domain/orsec";
import {
  CHAMP_MAX,
  ETATS_AXE,
  MOTIFS_ANNULATION_ROTATION,
  MOTIFS_REFUS_COMMUNIQUE,
  PRECISION_OUTILS_MAX,
  apercu,
  tonAxe,
  tonRotation,
  type Communique,
  type ConsigneAxe,
  type EtatAxe,
  type ModeleCommunique,
  type Point,
  type Rotation,
} from "../../domain/outilsMetier";
import { MAP_COLORS } from "../couleurs";
import { OutilsTerrain } from "./outilsTerrain";
import CarteOutils, { type Repere, type Trace } from "../components/CarteOutils";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { Badge, Chips, Empty, Field } from "./ui";
import { useToast } from "./useToast";


function Erreur({ err }: { err: string | null }) {
  return err ? <p className="pro-banner tone-danger is-compact is-wide" role="alert">{err}</p> : null;
}

/** Motif prédéfini en puces, précision dictée (obligatoire pour « autre »). */
function MotifForm({ codes, prefixe, bouton, onValider, onFermer }: {
  codes: readonly string[];
  prefixe: string;
  bouton: string;
  onValider: (motif: string, precision: string) => Promise<void>;
  onFermer: () => void;
}) {
  const { t } = useI18n();
  const space = useSpace();
  const [motif, setMotif] = useState("");
  const [precision, setPrecision] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  async function valider() {
    if (!motif) return setErr(t("om.motifRequis"));
    if (motif === "autre" && !precision.trim()) return setErr(t("om.preciserAutre"));
    setPending(true);
    setErr(null);
    try {
      await onValider(motif, precision.trim());
      onFermer();
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }
  return (
    <div className="pro-form">
      <Field label={t("om.motif")} wide>
        <Chips<string> label={t("om.motif")} value={motif} onChange={setMotif}
          options={codes.map((c) => ({ value: c, label: t(`${prefixe}.${c}`) }))} />
      </Field>
      <Field label={t(motif === "autre" ? "om.precisionAutre" : "om.precision")} wide>
        <TexteDictable rows={2} maxLength={PRECISION_OUTILS_MAX} value={precision} onChange={setPrecision} />
      </Field>
      <Erreur err={err} />
      <div className="rc-actions is-wide">
        <button type="button" className={btn(space, "primary")} disabled={pending} onClick={() => void valider()}>{bouton}</button>
        <button type="button" className={btn(space, "soft")} onClick={onFermer}>{t("om.fermer")}</button>
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- communiqués (module 4) */

function LigneCommunique({ c, peutValider }: { c: Communique; peutValider: boolean }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [refus, setRefus] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const ton = c.etat === "envoye" ? "success" : c.etat === "refuse" ? "neutral" : "warning";
  async function valider() {
    setErr(null);
    try {
      await outilsActions.valider(c.id);
      notify(t("om.com.envoye"));
    } catch (e) {
      setErr(errorMessage(e));
    }
  }
  return (
    <li>
      <div className="pro-list__row">
        <strong>{c.reference}</strong> <Badge tone={ton}>{t(`om.com.etat.${c.etat}`)}</Badge>{" "}
        {c.sms && <Badge tone="info">{t("om.com.sms")}</Badge>}
      </div>
      <p>{c.texte_fr}</p>
      <p dir="rtl" lang="ar">{c.texte_ar}</p>
      <p className="pro-sub">
        {t(`om.modele.${c.modele_code}`)} · {c.redacteur_fonction} · {formatDateTime(c.cree_le, lang)}
        {c.etat === "envoye" && ` · ${t("om.com.citoyens", { n: c.nb_citoyens })}`}
        {c.etat === "refuse" && c.motif_code && ` · ${t(`om.refus.${c.motif_code}`)}${c.motif_precision ? ` : ${c.motif_precision}` : ""}`}
      </p>
      {peutValider && c.etat === "a_valider" && !refus && (
        <div className="rc-actions">
          <button type="button" className={btn(space, "primary")} onClick={() => void valider()}>{t("om.com.valider")}</button>
          <button type="button" className={btn(space, "soft")} onClick={() => setRefus(true)}>{t("om.com.refuser")}</button>
        </div>
      )}
      {refus && (
        <MotifForm codes={MOTIFS_REFUS_COMMUNIQUE} prefixe="om.refus" bouton={t("om.com.refuser")}
          onValider={async (m, p) => { await outilsActions.refuser(c.id, m, p); notify(t("om.com.refuse")); }}
          onFermer={() => setRefus(false)} />
      )}
      <Erreur err={err} />
    </li>
  );
}

function Communiques({ plan }: { plan: Plan }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const vue = useCommuniques(plan.id, true);
  const [modele, setModele] = useState<ModeleCommunique | "">("");
  const [champs, setChamps] = useState<Record<string, string>>({});
  const [sms, setSms] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  if (vue.error) return <p className="pro-banner tone-danger is-compact">{vue.error}</p>;
  if (!vue.data) return <p className="pro-sub">…</p>;
  const v = vue.data;
  const choisi = v.modeles.find((m) => m.code === modele);

  async function rediger() {
    if (!choisi) return setErr(t("om.com.modeleRequis"));
    if (choisi.champs.some((c) => !(champs[c] ?? "").trim())) return setErr(t("om.com.champsRequis"));
    setPending(true);
    setErr(null);
    try {
      const valeurs = Object.fromEntries(choisi.champs.map((c) => [c, (champs[c] ?? "").trim()]));
      await outilsActions.rediger(plan.id, choisi.code, valeurs, sms);
      notify(t("om.com.redige"));
      setChamps({});
      setSms(false);
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <section aria-labelledby="om-com">
      <h3 id="om-com">{t("om.com.titre")}</h3>
      <p className="pro-sub">{t("om.com.lead")}</p>
      {v.peut_rediger && (
        <div className="pro-form">
          <Field label={t("om.com.modele")} wide>
            <Chips<ModeleCommunique | ""> label={t("om.com.modele")} value={modele}
              onChange={(m) => { setModele(m); setChamps({}); }}
              options={v.modeles.map((m) => ({ value: m.code, label: t(`om.modele.${m.code}`) }))} />
          </Field>
          {choisi?.champs.map((c) => (
            <Field key={c} label={t(`om.champ.${c}`)}>
              <input className="pro-input" maxLength={CHAMP_MAX} value={champs[c] ?? ""}
                onChange={(e) => setChamps({ ...champs, [c]: e.target.value })} />
            </Field>
          ))}
          {choisi && (
            <>
              <p className="pro-callout is-wide">{apercu(choisi, champs, lang)}</p>
              <label className="is-wide">
                <input type="checkbox" checked={sms} onChange={(e) => setSms(e.target.checked)} /> {t("om.com.demanderSms")}
              </label>
            </>
          )}
          <Erreur err={err} />
          <div className="rc-actions is-wide">
            <button type="button" className={btn(space, "primary")} disabled={pending} onClick={() => void rediger()}>
              {t("om.com.soumettre")}
            </button>
          </div>
        </div>
      )}
      {v.exercice && <p className="pro-banner tone-info is-compact">{t("om.com.exercice")}</p>}
      {v.communiques.length === 0 ? (
        <Empty>{t("om.com.vide")}</Empty>
      ) : (
        <ul className="pro-list">{v.communiques.map((c) => <LigneCommunique key={c.id} c={c} peutValider={v.peut_valider} />)}</ul>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------- axes (modules 2 et 8) */

function EtatConsigne({ etat, setEtat, consigne, setConsigne, deviation, setDeviation, consignesParEtat }: {
  etat: EtatAxe | "";
  setEtat: (e: EtatAxe | "") => void;
  consigne: ConsigneAxe | "";
  setConsigne: (c: ConsigneAxe | "") => void;
  deviation: string;
  setDeviation: (d: string) => void;
  consignesParEtat: Record<EtatAxe, ConsigneAxe[]>;
}) {
  const { t } = useI18n();
  return (
    <>
      <Field label={t("om.axe.etat")} wide>
        <Chips<EtatAxe | ""> label={t("om.axe.etat")} value={etat} onChange={(e) => { setEtat(e); setConsigne(""); }}
          options={ETATS_AXE.map((e) => ({ value: e, label: t(`om.axe.etat.${e}`) }))} />
      </Field>
      {etat && (
        <Field label={t("om.axe.consigne")} wide>
          <Chips<ConsigneAxe | ""> label={t("om.axe.consigne")} value={consigne} onChange={setConsigne}
            options={consignesParEtat[etat].map((c) => ({ value: c, label: t(`om.consigne.${c}`) }))} />
        </Field>
      )}
      {etat === "devie" && (
        <Field label={t("om.axe.deviation")} wide>
          <input className="pro-input" maxLength={CHAMP_MAX} value={deviation} onChange={(e) => setDeviation(e.target.value)} />
        </Field>
      )}
    </>
  );
}

function Axes({ plan }: { plan: Plan }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const vue = useAxes(plan.id, true);
  const [nom, setNom] = useState("");
  const [points, setPoints] = useState<Point[]>([]);
  const [etat, setEtat] = useState<EtatAxe | "">("");
  const [consigne, setConsigne] = useState<ConsigneAxe | "">("");
  const [deviation, setDeviation] = useState("");
  const [edition, setEdition] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  if (vue.error) return <p className="pro-banner tone-danger is-compact">{vue.error}</p>;
  if (!vue.data) return <p className="pro-sub">…</p>;
  const v = vue.data;

  function vider() {
    setNom(""); setPoints([]); setEtat(""); setConsigne(""); setDeviation(""); setEdition(null); setErr(null);
  }
  async function enregistrer() {
    if (!etat || !consigne) return setErr(t("om.axe.etatRequis"));
    try {
      if (edition !== null) {
        await outilsActions.etatAxe(edition, etat, deviation.trim(), consigne);
      } else {
        if (!nom.trim()) return setErr(t("om.axe.nomRequis"));
        if (points.length < 2) return setErr(t("om.axe.pointsRequis"));
        await outilsActions.creerAxe(plan.id, { nom: nom.trim(), points, etat, deviation: deviation.trim(), consigne_code: consigne });
      }
      notify(t("om.axe.enregistre"));
      vider();
    } catch (e) {
      setErr(errorMessage(e));
    }
  }
  const traces: Trace[] = [...v.axes, ...(points.length ? [{ id: "nouveau", nom: nom || "…", points, etat: etat || "ferme" }] : [])];

  return (
    <section aria-labelledby="om-axes">
      <h3 id="om-axes">{t("om.axe.titre")}</h3>
      <p className="pro-sub">{t(v.peut_ecrire ? "om.axe.leadEcrire" : "om.axe.lead")}</p>
      <CarteOutils label={t("om.axe.carte")} traces={traces} reperes={[]}
        onClic={v.peut_ecrire && edition === null ? (p) => setPoints((l) => [...l, p].slice(0, 50)) : undefined} />
      {v.peut_ecrire && (
        <div className="pro-form">
          {edition === null ? (
            <>
              <Field label={t("om.axe.nom")}>
                <input className="pro-input" maxLength={CHAMP_MAX} value={nom} onChange={(e) => setNom(e.target.value)} />
              </Field>
              <p className="pro-sub is-wide">
                {t("om.axe.points", { n: points.length })}{" "}
                {points.length > 0 && (
                  <button type="button" className={btn(space, "soft")} onClick={() => setPoints([])}>{t("om.axe.effacer")}</button>
                )}
              </p>
            </>
          ) : (
            <p className="pro-sub is-wide">{t("om.axe.changer", { nom: v.axes.find((a) => a.id === edition)?.nom ?? "" })}</p>
          )}
          <EtatConsigne etat={etat} setEtat={setEtat} consigne={consigne} setConsigne={setConsigne}
            deviation={deviation} setDeviation={setDeviation} consignesParEtat={v.consignes_par_etat} />
          <Erreur err={err} />
          <div className="rc-actions is-wide">
            <button type="button" className={btn(space, "primary")} onClick={() => void enregistrer()}>{t("om.axe.enregistrer")}</button>
            {edition !== null && <button type="button" className={btn(space, "soft")} onClick={vider}>{t("om.fermer")}</button>}
          </div>
        </div>
      )}
      {v.axes.length === 0 ? (
        <Empty>{t("om.axe.vide")}</Empty>
      ) : (
        <ul className="pro-list">
          {v.axes.map((a) => (
            <li key={a.id}>
              <div className="pro-list__row">
                <strong>{a.nom}</strong> <Badge tone={tonAxe(a.etat)}>{t(`om.axe.etat.${a.etat}`)}</Badge>{" "}
                <span className="pro-sub">{t("om.module", { n: a.module_numero })}</span>
              </div>
              <p>{lang === "ar" ? a.consigne_ar : a.consigne_fr}{a.deviation ? ` ${t("om.axe.par", { d: a.deviation })}` : ""}</p>
              <p className="pro-sub">{a.maj_fonction} · {formatDateTime(a.maj_le, lang)}</p>
              {v.peut_ecrire && v.module_numero === a.module_numero && edition !== a.id && (
                <button type="button" className={btn(space, "soft")}
                  onClick={() => { vider(); setEdition(a.id); }}>{t("om.axe.modifier")}</button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------- rotations (module 12) */

function LigneRotation({ r, nomSite, peutEcrire }: { r: Rotation; nomSite: string; peutEcrire: boolean }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [annuler, setAnnuler] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  async function avancer(action: "partir" | "arriver") {
    setErr(null);
    try {
      await outilsActions[action](r.id);
      notify(t(`om.rot.${action}Fait`));
    } catch (e) {
      setErr(errorMessage(e));
    }
  }
  return (
    <li>
      <div className="pro-list__row">
        <strong>{r.reference}</strong> <Badge tone={tonRotation(r.etat)}>{t(`om.rot.etat.${r.etat}`)}</Badge>
      </div>
      <p>{t("om.rot.ligne", { depart: r.depart, site: nomSite, p: r.personnes, v: r.vehicules })}</p>
      <p className="pro-sub">
        {formatDateTime(r.cree_le, lang)}
        {r.motif_code && ` · ${t(`om.annul.${r.motif_code}`)}`}
      </p>
      {peutEcrire && !annuler && (r.etat === "prevue" || r.etat === "en_route") && (
        <div className="rc-actions">
          {r.etat === "prevue" && <button type="button" className={btn(space, "primary")} onClick={() => void avancer("partir")}>{t("om.rot.partir")}</button>}
          {r.etat === "en_route" && <button type="button" className={btn(space, "primary")} onClick={() => void avancer("arriver")}>{t("om.rot.arriver")}</button>}
          <button type="button" className={btn(space, "soft")} onClick={() => setAnnuler(true)}>{t("om.rot.annuler")}</button>
        </div>
      )}
      {annuler && (
        <MotifForm codes={MOTIFS_ANNULATION_ROTATION} prefixe="om.annul" bouton={t("om.rot.annuler")}
          onValider={async (m, p) => { await outilsActions.annulerRotation(r.id, m, p); notify(t("om.rot.annule")); }}
          onFermer={() => setAnnuler(false)} />
      )}
      <Erreur err={err} />
    </li>
  );
}

function Rotations({ plan }: { plan: Plan }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const vue = useRotations(plan.id, true);
  const heb = useHebergementPlan(plan.id);
  const evac = useEvacuationsDuPlan(plan.id);
  const [site, setSite] = useState("");
  const [evacuation, setEvacuation] = useState("");
  const [depart, setDepart] = useState("");
  const [personnes, setPersonnes] = useState("");
  const [vehicules, setVehicules] = useState("");
  const [err, setErr] = useState<string | null>(null);
  if (vue.error) return <p className="pro-banner tone-danger is-compact">{vue.error}</p>;
  if (!vue.data) return <p className="pro-sub">…</p>;
  const v = vue.data;
  const sites = heb.data?.sites ?? [];
  const ouverts = sites.filter((s) => s.ouvert);
  const decidees = (evac.data ?? []).filter((e) => e.etat === "decidee");
  const nomSite = (id: number) => sites.find((s) => s.site.id === id)?.site.nom ?? `#${id}`;

  async function creer() {
    const p = Number(personnes);
    const n = Number(vehicules);
    if (!site || !depart.trim() || !(p >= 1) || !(n >= 1)) return setErr(t("om.rot.champsRequis"));
    setErr(null);
    try {
      await outilsActions.creerRotation(plan.id, {
        site_id: Number(site), evacuation_id: evacuation ? Number(evacuation) : null, depart: depart.trim(), personnes: p, vehicules: n,
      });
      notify(t("om.rot.prevue"));
      setDepart(""); setPersonnes(""); setVehicules("");
    } catch (e) {
      setErr(errorMessage(e));
    }
  }

  return (
    <section aria-labelledby="om-rot">
      <h3 id="om-rot">{t("om.rot.titre")}</h3>
      <p className="pro-sub">{t("om.rot.lead")}</p>
      {v.peut_ecrire && (ouverts.length === 0 ? (
        <p className="pro-banner tone-info is-compact">{t("om.rot.aucunSite")}</p>
      ) : (
        <div className="pro-form">
          <Field label={t("om.rot.site")} wide>
            <Chips<string> label={t("om.rot.site")} value={site} onChange={setSite}
              options={ouverts.map((s) => ({ value: String(s.site.id), label: s.site.nom }))} />
          </Field>
          {decidees.length > 0 && (
            <Field label={t("om.rot.evacuation")} wide>
              <Chips<string> label={t("om.rot.evacuation")} value={evacuation} onChange={setEvacuation}
                options={[{ value: "", label: t("om.rot.sansEvacuation") },
                  ...decidees.map((e) => ({ value: String(e.id), label: `${e.reference} ${e.zone_libelle}`.trim() }))]} />
            </Field>
          )}
          <Field label={t("om.rot.depart")}>
            <input className="pro-input" maxLength={CHAMP_MAX} value={depart} onChange={(e) => setDepart(e.target.value)} />
          </Field>
          <Field label={t("om.rot.personnes")}>
            <input className="pro-input" type="number" inputMode="numeric" min={1} value={personnes} onChange={(e) => setPersonnes(e.target.value)} />
          </Field>
          <Field label={t("om.rot.vehicules")}>
            <input className="pro-input" type="number" inputMode="numeric" min={1} value={vehicules} onChange={(e) => setVehicules(e.target.value)} />
          </Field>
          <Erreur err={err} />
          <div className="rc-actions is-wide">
            <button type="button" className={btn(space, "primary")} onClick={() => void creer()}>{t("om.rot.prevoir")}</button>
          </div>
        </div>
      ))}
      {v.rotations.length === 0 ? (
        <Empty>{t("om.rot.vide")}</Empty>
      ) : (
        <ul className="pro-list">
          {[...v.rotations].reverse().map((r) => <LigneRotation key={r.id} r={r} nomSite={nomSite(r.site_id)} peutEcrire={v.peut_ecrire} />)}
        </ul>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------- sites et évacuations (module 7) */

function SitesEtEvacuations({ plan, ecrire }: { plan: Plan; ecrire: boolean }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const { user } = useAuth();
  const heb = useHebergementPlan(plan.id);
  const liens = useLiensEvacuation(plan.id, true);
  const evac = useEvacuationsDuPlan(plan.id);
  const [aPlacer, setAPlacer] = useState("");
  const [site, setSite] = useState("");
  const [evacuation, setEvacuation] = useState("");
  const [personnes, setPersonnes] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const sites = heb.data?.sites ?? [];
  // Placer un site : le PCF du module 7 seulement (le serveur le vérifie aussi).
  const peutPlacer = ecrire && user?.role_code === "directeur_module";
  const ouverts = sites.filter((s) => s.ouvert);
  const decidees = (evac.data ?? []).filter((e) => e.etat === "decidee");
  const reperes: Repere[] = sites
    .filter((s) => s.site.latitude != null && s.site.longitude != null)
    .map((s) => ({
      id: s.site.id,
      nom: s.site.nom,
      position: [s.site.latitude as number, s.site.longitude as number],
      couleur: s.ouvert ? MAP_COLORS.success : MAP_COLORS.neutral,
    }));

  async function placer(p: Point) {
    if (!aPlacer) return;
    setErr(null);
    try {
      await hebergementActions.positionner(Number(aPlacer), p[0], p[1]);
      notify(t("om.site.place"));
      setAPlacer("");
    } catch (e) {
      setErr(errorMessage(e));
    }
  }
  async function lier() {
    const n = Number(personnes);
    if (!site || !evacuation || !(n >= 0) || personnes === "") return setErr(t("om.site.champsRequis"));
    setErr(null);
    try {
      await outilsActions.lier(plan.id, Number(site), Number(evacuation), n);
      notify(t("om.site.lie"));
      setPersonnes("");
    } catch (e) {
      setErr(errorMessage(e));
    }
  }
  const nomSite = (id: number) => sites.find((s) => s.site.id === id)?.site.nom ?? `#${id}`;

  return (
    <section aria-labelledby="om-sites">
      <h3 id="om-sites">{t("om.site.titre")}</h3>
      <p className="pro-sub">{t("om.site.lead")}</p>
      <CarteOutils label={t("om.site.carte")} traces={[]} reperes={reperes}
        onClic={peutPlacer && aPlacer ? (p) => void placer(p) : undefined} />
      {peutPlacer && sites.length > 0 && (
        <Field label={t("om.site.aPlacer")} wide>
          <Chips<string> label={t("om.site.aPlacer")} value={aPlacer} onChange={setAPlacer}
            options={sites.map((s) => ({ value: String(s.site.id), label: s.site.nom }))} />
        </Field>
      )}
      {aPlacer && <p className="pro-sub">{t("om.site.cliquer")}</p>}
      {ecrire && ouverts.length > 0 && decidees.length > 0 && (
        <div className="pro-form">
          <Field label={t("om.site.site")} wide>
            <Chips<string> label={t("om.site.site")} value={site} onChange={setSite}
              options={ouverts.map((s) => ({ value: String(s.site.id), label: s.site.nom }))} />
          </Field>
          <Field label={t("om.site.evacuation")} wide>
            <Chips<string> label={t("om.site.evacuation")} value={evacuation} onChange={setEvacuation}
              options={decidees.map((e) => ({ value: String(e.id), label: `${e.reference} ${e.zone_libelle}`.trim() }))} />
          </Field>
          <Field label={t("om.site.personnes")}>
            <input className="pro-input" type="number" inputMode="numeric" min={0} value={personnes} onChange={(e) => setPersonnes(e.target.value)} />
          </Field>
          <div className="rc-actions is-wide">
            <button type="button" className={btn(space, "primary")} onClick={() => void lier()}>{t("om.site.lier")}</button>
          </div>
        </div>
      )}
      <Erreur err={err} />
      {(liens.data ?? []).length === 0 ? (
        <Empty>{t("om.site.vide")}</Empty>
      ) : (
        <ul className="pro-list">
          {(liens.data ?? []).map((l) => (
            <li key={l.id}>
              <div className="pro-list__row">
                <strong>{l.evacuation_reference}</strong> {l.zone_libelle} → {nomSite(l.site_id)}
              </div>
              <p>{t("om.site.prevues", { n: l.personnes_prevues })}</p>
              {ecrire && (
                <button type="button" className={btn(space, "soft")}
                  onClick={() => void outilsActions.delier(l.id).catch((e) => setErr(errorMessage(e)))}>{t("om.site.retirer")}</button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------- panneau */

export function OutilsMetier({ plan }: { plan: Plan }) {
  const { t } = useI18n();
  const droits = useDroitsOutils(plan.id);
  if (droits.error) return <p className="pro-banner tone-danger is-compact">{droits.error}</p>;
  if (!droits.data) return <p className="pro-sub">…</p>;
  const d = droits.data;
  const aucun = !d.communiques.lire && !d.axes.lire && !d.rotations.lire && !d.evacuations_sites.lire
    && !d.reseaux.lire && !d.distributions.lire && !d.sante.lire && !d.degats.lire;
  return (
    <div>
      <p className="pro-sub">{t("om.lead")}</p>
      {plan.etat !== "declenche" && <p className="pro-banner tone-info is-compact">{t("om.ferme")}</p>}
      {aucun && <Empty>{t("om.aucun")}</Empty>}
      {d.communiques.lire && <Communiques plan={plan} />}
      {d.axes.lire && <Axes plan={plan} />}
      {d.evacuations_sites.lire && <SitesEtEvacuations plan={plan} ecrire={d.evacuations_sites.ecrire} />}
      {d.rotations.lire && <Rotations plan={plan} />}
      <OutilsTerrain plan={plan} droits={{ reseaux: d.reseaux.lire, distributions: d.distributions.lire, sante: d.sante.lire,
        degats: d.degats.lire }} />
    </div>
  );
}
