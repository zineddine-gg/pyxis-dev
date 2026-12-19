// Coordination de l'intervention (OC-12 C5, D31, élargie le 05/12) : la Protection civile et TOUS les modules engagés
// sur une alerte confirmée se coordonnent (modules alertés de la case « Intervention » du type, module 2 associé,
// modules en renfort ; liste calculée par le serveur).
// 1. la liste des alertes coordonnées (PCO des modules engagés ; PCF et autorité en lecture, pour les situations que
//    l'application leur montre déjà) ;
// 2. le détail d'une alerte (?alerte=, lien d'une notification) : modules engagés et leurs PCO, périmètre de sécurité
//    (rayon, consigne) et son cercle sur la carte, interventions, fil commun ;
// 3. les PCO des modules engagés écrivent dans le fil (`peut_ecrire`) : type de message choisi dans une liste, phrases
//    toutes prêtes, texte dictable, à tous les modules engagés ou à certains ; seule la Protection civile pose ou
//    modifie le périmètre (`peut_definir_perimetre`) : rayon et consigne proposés d'un clic, consigne dictable, centre
//    par défaut au lieu de l'alerte ou point cliqué sur la carte.
// Une alerte maîtrisée ou close reste lisible ; le serveur n'y accepte plus rien.

import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { coordinationActions, useCoordination, useCoordinations } from "../../../application/coordinationSecurite";
import { useI18n } from "../../../application/i18n";
import { useZonesInterdites } from "../../../application/interdictions";
import { errorMessage } from "../../../application/useAsync";
import {
  CATEGORIES,
  CONSIGNES_PERIMETRE,
  CONSIGNE_MAX,
  MODELES_PAR_CATEGORIE,
  RAYONS,
  RAYON_MAX,
  RAYON_MIN,
  STATUTS_ACTIFS,
  TEXTE_MAX,
  categorieConnue,
  modulesVisables,
  rayonValide,
  type CategorieMessage,
  type Coordination,
  type CoordinationResume,
  type MessageSecurite,
  type ModuleRef,
} from "../../../domain/coordinationSecurite";
import type { Coords } from "../../../domain/geo";
import { ETATS_INTERVENTION } from "../../../domain/orsec";
import TexteDictable from "../../components/TexteDictable";
import { formatDateTime } from "../../format";
import type { SignalementDuPlan } from "../espacePlanEtat";
import { btn, useSpace } from "../space";
import { ErreurChargement } from "../suiviPlan";
import { useToast } from "../useToast";
import { couchesInterdites, legendeInterdite } from "../zonesInterdites";
import { BadgeExercice, BandeauExercice } from "../marqueExercice";
import { Badge, Dl, Drawer, Empty, Field, Legend, PageHead, ProMap, type MapPoint, type MapZone, type Tone } from "../ui";
import { MAP_COLORS } from "../../couleurs";
import "../renforts.css";
import "../suivi.css";

const TONE_ROLE: Record<string, Tone> = { secours: "danger", securite: "info", module: "info", lecture: "neutral" };
const TONE_CATEGORIE: Record<CategorieMessage, Tone> = {
  information: "neutral",
  perimetre: "danger",
  fermeture_route: "warning",
  evacuation_secteur: "danger",
  point_regroupement: "info",
  acces_secours: "warning",
  besoin_appui: "danger",
  point_terrain: "info",
  mission_terminee: "success",
};
const PROTECTION_CIVILE = 1;

function actif(statut: string): boolean {
  return STATUTS_ACTIFS.includes(statut);
}

const rayonTexte = (m: number) => (m < 1000 ? `${m} m` : `${String(m / 1000).replace(".", ",")} km`);

/** « Protection civile » pour le module 1, sinon « Module n — nom ». */
function useLibelleModule() {
  const { t } = useI18n();
  return (m: { numero: number; nom?: string | null }) =>
    m.numero === PROTECTION_CIVILE
      ? t("cs.pc")
      : m.nom
        ? t("cs.moduleN", { n: m.numero, nom: m.nom })
        : t("cs.moduleNum", { n: m.numero });
}

/** `duPlan` (espace du plan, 17/12) : seulement les alertes coordonnées qui relèvent du plan. */
export default function CoordinationSecuritePage({ duPlan }: { duPlan?: (s: SignalementDuPlan) => boolean } = {}) {
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const liste = useCoordinations();
  const alerteId = Number(params.get("alerte")) || null;
  const rows = (liste.data ?? []).filter((c) => !duPlan || duPlan(c.signalement));
  const enCours = rows.filter((c) => actif(c.signalement.statut));
  const terminees = rows.filter((c) => !actif(c.signalement.statut));
  const ouvrir = (c: CoordinationResume) => setParams({ alerte: String(c.signalement.id) });

  return (
    <div className="rc-page">
      <PageHead title={t("cs.title")} lead={t("cs.lead")} leadPlus={<p>{t("cs.leadPlus")}</p>} />
      {liste.error && <ErreurChargement message={liste.error} onReload={liste.reload} />}
      {!liste.data && !liste.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {liste.data && rows.length === 0 && <Empty>{t("cs.empty")}</Empty>}
      {enCours.length > 0 && <ListeCoordinations rows={enCours} onOpen={ouvrir} />}
      {terminees.length > 0 && (
        <details className="pro-plus">
          <summary>{t("cs.closed", { n: terminees.length })}</summary>
          <ListeCoordinations rows={terminees} onOpen={ouvrir} />
        </details>
      )}
      {alerteId && <CoordinationDrawer key={alerteId} signalementId={alerteId} onClose={() => setParams({})} />}
    </div>
  );
}

function ListeCoordinations({ rows, onOpen }: { rows: CoordinationResume[]; onOpen: (c: CoordinationResume) => void }) {
  const { t, lang } = useI18n();
  return (
    <ul className="op-list">
      {rows.map((c) => {
        const s = c.signalement;
        return (
          <li key={s.id}>
            <button
              type="button"
              className={`op-row grav-${s.gravite ?? 1}${actif(s.statut) ? "" : " is-closed"}`}
              onClick={() => onOpen(c)}
            >
              <span className="op-row__main">
                <span className="op-row__ref">
                  {s.reference} · {s.commune} <BadgeExercice actif={s.exercice} />
                </span>
                <strong>{s.type_libelle ?? t("cs.alert")}</strong>
                <span className="op-row__desc">
                  {t("cs.modulesCount", { n: c.modules_engages_nb })} ·{" "}
                  {c.perimetre ? t("cs.perimeterShort", { r: c.perimetre.rayon_m }) : t("cs.noPerimeter")} ·{" "}
                  {t("cs.messagesCount", { n: c.messages })}
                  {c.dernier_message_le && ` · ${t("cs.lastMessage", { date: formatDateTime(c.dernier_message_le, lang) })}`}
                </span>
              </span>
              <span className="op-row__side">
                <Badge tone={actif(s.statut) ? "warning" : "neutral"}>{t(`statut.${s.statut}`)}</Badge>
                <Badge tone={TONE_ROLE[c.mon_role] ?? "neutral"}>{t(`cs.role.${c.mon_role}`)}</Badge>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function CoordinationDrawer({ signalementId, onClose }: { signalementId: number; onClose: () => void }) {
  const { t } = useI18n();
  const detail = useCoordination(signalementId);
  const c = detail.data;
  return (
    <Drawer title={c ? `${t("cs.title")} — ${c.signalement.reference}` : t("cs.title")} onClose={onClose}>
      {detail.error && <ErreurChargement message={detail.error} onReload={detail.reload} />}
      {!c && !detail.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {c && <CoordinationDetail coordination={c} />}
    </Drawer>
  );
}

function CoordinationDetail({ coordination: c }: { coordination: Coordination }) {
  const { t, lang, tc } = useI18n();
  const libelle = useLibelleModule();
  const s = c.signalement;

  return (
    <div className="op-drawer suivi-detail">
      <BandeauExercice actif={s.exercice} />
      <div className="op-drawer__badges">
        <Badge tone={actif(s.statut) ? "warning" : "neutral"}>{t(`statut.${s.statut}`)}</Badge>
        <Badge tone={TONE_ROLE[c.mon_role] ?? "neutral"}>
          {c.mon_role === "module" && c.mon_module ? t("cs.role.moduleN", { n: c.mon_module.numero }) : t(`cs.role.${c.mon_role}`)}
        </Badge>
      </div>
      {!actif(s.statut) && <p className="pro-banner tone-info is-compact">{t("cs.finished")}</p>}
      <Dl
        items={[
          [t("cs.alert"), `${s.reference} — ${s.type_libelle ?? "—"}`],
          [t("cs.commune"), s.commune],
          [t("cs.confirmed"), s.decide_le ? formatDateTime(s.decide_le, lang) : "—"],
        ]}
      />

      <h4>{t("cs.engaged", { n: c.modules_engages.length })}</h4>
      <p className="pro-sub">{t("cs.engagedHint")}</p>
      <ul className="pro-list">
        {c.modules_engages.map((m) => (
          <li key={m.module.id}>
            <strong>{libelle(m.module)}</strong> <Badge tone="neutral">{t(`cs.motif.${m.motif}`)}</Badge>
            <br />
            <small>
              {t("cs.pco")} : {m.pco.length ? m.pco.map((p) => p.nom_complet).join(", ") : t("cs.nobody")}
            </small>
          </li>
        ))}
      </ul>

      <h4>{t("cs.perimeter")}</h4>
      <PerimetreVue coordination={c} />

      <h4>{t("cs.thread", { n: c.fil.length })}</h4>
      <Fil coordination={c} />

      {c.interventions.length > 0 && (
        <details className="pro-plus">
          <summary>{t("cs.interventions", { n: c.interventions.length })}</summary>
          <ul className="pro-list">
            {c.interventions.map((i) => (
              <li key={i.id}>
                <strong>{i.reference}</strong> — {t("sp.moduleN", { n: i.module_numero })} ({tc(i.module_nom)}) · {i.responsable} ·{" "}
                {i.etat in ETATS_INTERVENTION ? t(`dom.etatIntervention.${i.etat}`) : i.etat}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

/** Périmètre : rayon, consigne, cercle sur la carte ; formulaire pour la Protection civile. */
function PerimetreVue({ coordination: c }: { coordination: Coordination }) {
  const { t, lang } = useI18n();
  const s = c.signalement;
  const p = c.perimetre;
  const lieu: Coords | null = s.latitude !== null && s.longitude !== null ? [s.latitude, s.longitude] : null;
  const [centre, setCentre] = useState<Coords | null>(null);
  const centreAffiche: Coords | null = centre ?? (p ? [p.lat, p.lng] : lieu);
  // OC-12 C4 (D30) : zones interdites d'accès autour de l'intervention (violet).
  const interdites = useZonesInterdites();
  const couches = couchesInterdites(interdites.data ?? [], t);

  const zones: MapZone[] = [
    ...couches.zones,
    ...(p
      ? [{ id: "perimetre", pos: [p.lat, p.lng] as Coords, radius: p.rayon_m, color: MAP_COLORS.danger, label: t("cs.perimeter"), sub: t("cs.perimeterShort", { r: p.rayon_m }), solid: true }]
      : []),
  ];
  const points: MapPoint[] = [
    ...couches.points,
    ...(lieu ? [{ id: "alerte", pos: lieu, color: MAP_COLORS.warning, label: s.reference, sub: s.commune }] : []),
    ...(centre ? [{ id: "centre", pos: centre, color: MAP_COLORS.info, label: t("cs.newCenter") }] : []),
  ];

  return (
    <>
      {p ? (
        <Dl
          items={[
            [t("cs.radius"), t("cs.meters", { n: p.rayon_m.toLocaleString() })],
            [t("cs.instruction"), p.consigne ? <span key="consigne" className="suivi-texte">{p.consigne}</span> : "—"],
            [t("cs.updated"), p.maj_le ? `${formatDateTime(p.maj_le, lang)}${p.maj_par ? ` · ${p.maj_par.nom_complet}` : ""}` : "—"],
          ]}
        />
      ) : (
        <p className="pro-sub">{t("cs.noPerimeterYet")}</p>
      )}
      {/* Carte aussi pour une alerte sans position : la Protection civile y place le centre du périmètre. */}
      {(zones.length > 0 || points.length > 0 || c.peut_definir_perimetre) && (
        <>
          <Legend
            items={[
              ...(p ? [{ color: MAP_COLORS.danger, label: t("cs.perimeter") }] : []),
              ...(lieu ? [{ color: MAP_COLORS.warning, label: t("cs.alertPlace") }] : []),
              ...(centre ? [{ color: MAP_COLORS.info, label: t("cs.newCenter") }] : []),
              ...(couches.zones.length + couches.points.length > 0 ? [legendeInterdite(t)] : []),
            ]}
          />
          <ProMap
            points={points}
            zones={zones}
            height={260}
            center={centreAffiche ?? undefined}
            zoom={centreAffiche ? 14 : 10}
            onPick={c.peut_definir_perimetre ? setCentre : undefined}
          />
        </>
      )}
      {c.peut_definir_perimetre && (
        <PerimetreForm key={`${p?.rayon_m ?? ""}-${p?.maj_le ?? ""}`} coordination={c} centre={centre} lieu={lieu} onCentre={setCentre} />
      )}
    </>
  );
}

function PerimetreForm({
  coordination: c,
  centre,
  lieu,
  onCentre,
}: {
  coordination: Coordination;
  centre: Coords | null;
  lieu: Coords | null;
  onCentre: (pos: Coords | null) => void;
}) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const p = c.perimetre;
  const [rayon, setRayon] = useState(p ? String(p.rayon_m) : "");
  const [consigne, setConsigne] = useState(p?.consigne ?? "");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const sansCentre = !centre && !p && !lieu;
  const consignes = Array.from({ length: CONSIGNES_PERIMETRE }, (_, i) => t(`cs.consigne.${i + 1}`));

  /** Une consigne toute prête : ajoutée à la consigne (ou retirée si elle y est déjà). */
  function basculerConsigne(phrase: string) {
    const parts = consigne
      .split(/\s*;\s*/)
      .map((x) => x.trim())
      .filter(Boolean);
    const suivantes = parts.includes(phrase) ? parts.filter((x) => x !== phrase) : [...parts, phrase];
    setConsigne(suivantes.join(" ; "));
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!rayonValide(rayon)) {
      setErreur(t("cs.radiusError", { min: RAYON_MIN, max: RAYON_MAX }));
      return;
    }
    if (consigne.trim().length > CONSIGNE_MAX) {
      setErreur(t("cs.instructionError", { max: CONSIGNE_MAX }));
      return;
    }
    if (sansCentre) {
      setErreur(t("cs.centerError"));
      return;
    }
    // Centre : le point cliqué, sinon le centre actuel du périmètre, sinon (rien d'envoyé) le lieu de l'alerte.
    const pos = centre ?? (p ? ([p.lat, p.lng] as Coords) : null);
    setPending(true);
    setErreur(null);
    try {
      await coordinationActions.perimetre(c.signalement.id, {
        rayon_m: Number(rayon),
        ...(pos ? { lat: pos[0], lng: pos[1] } : {}),
        consigne: consigne.trim() || null,
      });
      onCentre(null);
      notify(t("cs.perimeterSaved"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form pro-callout" onSubmit={submit} noValidate>
      <strong className="is-wide">{p ? t("cs.perimeterEdit") : t("cs.perimeterSet")}</strong>
      <Field label={t("cs.radius")} hint={t("cs.radiusHint", { min: RAYON_MIN, max: RAYON_MAX })} wide>
        <div className="renfort-suggestions" role="group" aria-label={t("cs.radius")}>
          {RAYONS.map((r) => (
            <button key={r} type="button" className={rayon === String(r) ? "is-active" : ""} aria-pressed={rayon === String(r)} onClick={() => setRayon(String(r))}>
              {rayonTexte(r)}
            </button>
          ))}
        </div>
        <input
          className="pro-input"
          type="number"
          inputMode="numeric"
          min={RAYON_MIN}
          max={RAYON_MAX}
          step={10}
          required
          value={rayon}
          aria-label={t("cs.radiusOther")}
          placeholder={t("cs.radiusOther")}
          aria-invalid={rayon !== "" && !rayonValide(rayon)}
          onChange={(e) => setRayon(e.target.value)}
        />
      </Field>
      <Field label={t("cs.instruction")} hint={t("cs.instructionHint", { max: CONSIGNE_MAX })} wide>
        <div className="renfort-suggestions" role="group" aria-label={t("cs.instructionChoose")}>
          {consignes.map((phrase) => {
            const choisie = consigne.split(/\s*;\s*/).map((x) => x.trim()).includes(phrase);
            return (
              <button key={phrase} type="button" className={choisie ? "is-active" : ""} aria-pressed={choisie} onClick={() => basculerConsigne(phrase)}>
                {phrase}
              </button>
            );
          })}
        </div>
        <TexteDictable rows={2} maxLength={CONSIGNE_MAX} value={consigne} onChange={setConsigne} />
      </Field>
      <p className="pro-sub is-wide">
        {centre
          ? t("cs.centerPicked", { lat: centre[0], lng: centre[1] })
          : p
            ? t("cs.centerCurrent")
            : lieu
              ? t("cs.centerAlert")
              : t("cs.centerNone")}{" "}
        {centre && (
          <button type="button" className={btn(space, "soft", true)} onClick={() => onCentre(null)}>
            {t("cs.centerReset")}
          </button>
        )}
      </p>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "primary")} disabled={pending}>
          {pending ? t("sp.sending") : t("cs.perimeterSave")}
        </button>
      </div>
    </form>
  );
}

/** Auteur d'un message : la Protection civile ou le module (numéro déduit du côté pour un ancien message). */
function useAuteur() {
  const { t } = useI18n();
  const libelle = useLibelleModule();
  return (m: MessageSecurite) =>
    m.module_numero === null ? m.cote_libelle : m.module_numero === PROTECTION_CIVILE ? t("cs.role.secours") : t("cs.role.moduleOf", { module: libelle({ numero: m.module_numero, nom: m.module?.nom }) });
}

/** Fil commun des modules engagés ; formulaire si `peut_ecrire`. */
function Fil({ coordination: c }: { coordination: Coordination }) {
  const { t, lang } = useI18n();
  const { user } = useAuth();
  const auteur = useAuteur();
  const libelle = useLibelleModule();
  const nomDe = (numero: number) => {
    const m = c.modules_engages.find((x) => x.module.numero === numero)?.module;
    return libelle(m ?? { numero });
  };

  return (
    <>
      {c.fil.length === 0 ? (
        <p className="pro-sub">{t("cs.threadEmpty")}</p>
      ) : (
        <ol className="suivi-fil" aria-live="polite">
          {c.fil.map((m) => {
            const cat = categorieConnue(m.categorie);
            return (
              <li key={m.id} className={m.auteur.id === user?.id ? "is-mine" : ""}>
                <small>
                  <Badge tone={TONE_CATEGORIE[cat]}>{t(`cs.cat.${cat}`)}</Badge> {auteur(m)} · {m.auteur.nom_complet} ·{" "}
                  {formatDateTime(m.cree_le, lang)}
                </small>
                <small>
                  {m.destinataires.length
                    ? t("cs.to", { list: m.destinataires.map(nomDe).join(", ") })
                    : t("cs.toAll")}
                </small>
                <span className="suivi-texte">{m.texte}</span>
              </li>
            );
          })}
        </ol>
      )}
      {c.peut_ecrire && <MessageForm coordination={c} />}
    </>
  );
}

function MessageForm({ coordination: c }: { coordination: Coordination }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const libelle = useLibelleModule();
  const [categorie, setCategorie] = useState<CategorieMessage | null>(null);
  const [texte, setTexte] = useState("");
  const [cibler, setCibler] = useState(false);
  const [cibles, setCibles] = useState<number[]>([]);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const visables: ModuleRef[] = modulesVisables(c);
  const modeles = categorie
    ? Array.from({ length: MODELES_PAR_CATEGORIE[categorie] }, (_, i) => t(`cs.tpl.${categorie}.${i + 1}`))
    : [];

  /** Phrase toute prête : remplace un champ vide, sinon s'ajoute à la suite (on peut ensuite dicter la précision). */
  function ajouterModele(phrase: string) {
    const actuel = texte.trim();
    if (actuel.includes(phrase)) return;
    setTexte(actuel ? `${actuel}\n${phrase}` : phrase);
  }

  function basculerCible(numero: number) {
    setCibles((xs) => (xs.includes(numero) ? xs.filter((n) => n !== numero) : [...xs, numero].sort((a, b) => a - b)));
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!categorie) {
      setErreur(t("cs.categoryError"));
      return;
    }
    const n = texte.trim().length;
    if (n < 1 || n > TEXTE_MAX) {
      setErreur(t("cs.messageError", { max: TEXTE_MAX }));
      return;
    }
    if (cibler && cibles.length === 0) {
      setErreur(t("cs.recipientsError"));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await coordinationActions.ecrire(c.signalement.id, {
        texte: texte.trim(),
        categorie,
        ...(cibler ? { destinataires: cibles } : {}),
      });
      setTexte("");
      setCategorie(null);
      setCibler(false);
      setCibles([]);
      notify(t("cs.messageSent"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form pro-callout" onSubmit={submit} noValidate>
      <strong className="is-wide">{t("cs.newMessage")}</strong>
      <Field label={t("cs.category")} hint={t("cs.categoryHint")} wide>
        <div className="renfort-suggestions" role="group" aria-label={t("cs.category")}>
          {CATEGORIES.map((code) => (
            <button key={code} type="button" className={categorie === code ? "is-active" : ""} aria-pressed={categorie === code} onClick={() => setCategorie(code)}>
              {t(`cs.cat.${code}`)}
            </button>
          ))}
        </div>
      </Field>
      {modeles.length > 0 && (
        <Field label={t("cs.templates")} hint={t("cs.templatesHint")} wide>
          <div className="renfort-suggestions" role="group" aria-label={t("cs.templates")}>
            {modeles.map((phrase) => {
              const pris = texte.includes(phrase);
              return (
                <button key={phrase} type="button" className={pris ? "is-active" : ""} aria-pressed={pris} onClick={() => ajouterModele(phrase)}>
                  {phrase}
                </button>
              );
            })}
          </div>
        </Field>
      )}
      <Field label={t("cs.message")} hint={t("cs.messageHint", { max: TEXTE_MAX })} wide>
        <TexteDictable rows={3} maxLength={TEXTE_MAX} value={texte} onChange={setTexte} />
      </Field>
      <Field label={t("cs.recipients")} wide>
        <div className="renfort-suggestions" role="group" aria-label={t("cs.recipients")}>
          <button type="button" className={!cibler ? "is-active" : ""} aria-pressed={!cibler} onClick={() => setCibler(false)}>
            {t("cs.recipientsAll", { n: visables.length })}
          </button>
          <button type="button" className={cibler ? "is-active" : ""} aria-pressed={cibler} disabled={visables.length === 0} onClick={() => setCibler(true)}>
            {t("cs.recipientsSome")}
          </button>
        </div>
        {cibler && (
          <div className="renfort-suggestions" role="group" aria-label={t("cs.recipientsChoose")} style={{ marginTop: 8 }}>
            {visables.map((m) => (
              <button key={m.id} type="button" className={cibles.includes(m.numero) ? "is-active" : ""} aria-pressed={cibles.includes(m.numero)} onClick={() => basculerCible(m.numero)}>
                {libelle(m)}
              </button>
            ))}
          </div>
        )}
        {cibler && c.mon_role !== "secours" && <p className="pro-sub">{t("cs.recipientsPcInformed")}</p>}
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "primary")} disabled={pending || texte.trim().length === 0 || !categorie}>
          {pending ? t("sp.sending") : t("cs.send")}
        </button>
      </div>
    </form>
  );
}
