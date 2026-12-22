// L4 (EQ02-453) : postes de commandement d'un plan déclenché (décret 19-59, art. 31 et 38).
// - La tente du PCO est installée sur le terrain par la Protection civile (« Installer la tente ici »), déplacée ou
//   fermée par elle ; les PCO des modules engagés la rejoignent (« Rejoindre la tente ») et la quittent.
// - Le poste fixe, où se regroupent les PCF, est choisi par l'autorité du plan (ou son représentant), jamais par un PCF,
//   dans les lieux prédéfinis du territoire (tests du 15/12 et du 22/12) : ni GPS ni point libre, réservés à la tente du PCO.
// - Position de la tente : GPS de l'appareil, seulement avec l'accord du responsable (enregistré, révocable), ou point choisi sur
//   la carte. Chaque position est gardée (historique repliable, déplacements sur la carte à la demande).
// Emplacements et motifs : puces prédéfinies ; précision dictée (choix de l'application). Le serveur contrôle les droits.

import { useState, type FormEvent } from "react";
import { useI18n } from "../../application/i18n";
import { posteActions, usePostesPlan } from "../../application/postes";
import { useRafraichissement } from "../../application/live";
import { errorMessage } from "../../application/useAsync";
import { positionAppareil } from "../../data/postesApi";
import type { Coords } from "../../domain/geo";
import type { Plan } from "../../domain/orsec";
import {
  EMPLACEMENTS_TENTE,
  erreurMotifPoste,
  MOTIFS_DEPART,
  MOTIFS_DEPLACEMENT,
  MOTIFS_FERMETURE,
  presents,
  PRECISION_POSTE_MAX,
  PRECISION_POSTE_MIN,
  type EmplacementFixe,
  type LieuFixe,
  type MotifDeplacement,
  type PositionSaisie,
  type PosteCommandement,
  type PostesPlan,
} from "../../domain/postes";
import PhrasesRapides from "../components/PhrasesRapides";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { useToast } from "./useToast";
import { Badge, Chips, Drawer, Empty, Field, Legend, ProMap, type MapPoint } from "./ui";
import { COULEUR_FIXE, COULEUR_TENTE, COULEUR_TRACE, legendePostes, point, type Traduire } from "./postesCarte";
import { useConfirmer } from "./useConfirmer";

function sourceTexte(t: Traduire, source: string, precision: number | null): string {
  return source === "gps" ? t("pc.source.gps", { m: precision ?? "?" }) : t(`pc.source.${source}`);
}

/* ------------------------------------------------------------------ bloc du plan */

type Dialogue =
  | { quoi: "installer" }
  | { quoi: "deplacer"; tente: PosteCommandement }
  | { quoi: "fermer"; tente: PosteCommandement }
  | { quoi: "quitter"; tente: PosteCommandement }
  | { quoi: "fixe" };

/** Postes de commandement d'un plan : carte, tentes et poste fixe, boutons selon les droits donnés par le serveur. */
/** `sansCarte` (suite 10, tâche 72 : une seule carte par vue) : les postes sont déjà sur la carte de la vue ; ici, seuls
 *  la liste et les boutons. */
export function PostesCommandement({ plan, sansCarte = false }: { plan: Plan; sansCarte?: boolean }) {
  const { t, tc } = useI18n();
  const etat = usePostesPlan(plan.id);
  useRafraichissement(plan.etat === "declenche", etat.reload);
  const d = etat.data;
  if (etat.error) return null; // Compte sans droit de lecture : rien à montrer.
  const ouvertes = d?.tentes.filter((x) => x.ouvert) ?? [];
  const aAgir = !!d && (d.peut_installer || d.peut_poste_fixe || ouvertes.some((x) => x.actions.rejoindre));
  return (
    <details className="pro-plus" open={aAgir}>
      <summary>
        {t("pc.summary", { t: ouvertes.length, f: t(d?.poste_fixe?.ouvert ? "pc.fixeOui" : "pc.fixeNon") })}
      </summary>
      {d && <PostesContenu plan={plan} d={d} t={t} tc={tc} sansCarte={sansCarte} />}
    </details>
  );
}

function PostesContenu({ plan, d, t, tc, sansCarte }: { plan: Plan; d: PostesPlan; t: Traduire; tc: (s: string) => string; sansCarte: boolean }) {
  const confirmer = useConfirmer();
  const { lang } = useI18n();
  const { notify, fail } = useToast();
  const space = useSpace();
  const [dialogue, setDialogue] = useState<Dialogue | null>(null);
  const [trace, setTrace] = useState(false);
  const [pending, setPending] = useState(false);
  const ouvertes = d.tentes.filter((x) => x.ouvert);
  const fermees = d.tentes.filter((x) => !x.ouvert);
  const fixe = d.poste_fixe;
  const visibles = [...ouvertes, ...(fixe ? [fixe] : [])];
  const points: MapPoint[] = [
    ...(trace
      ? visibles.flatMap((p) =>
          p.historique.slice(1).map(
            (h, i): MapPoint => ({
              id: `trace-${p.id}-${i}`,
              pos: [h.latitude, h.longitude],
              color: COULEUR_TRACE,
              size: 5,
              label: formatDateTime(h.cree_le, lang),
              sub: `${t(`pc.m.${h.motif_code}`)} · ${tc(h.auteur)}`,
            }),
          ),
        )
      : []),
    ...visibles.map((p) => point(p, t, tc)),
  ];
  const centre: Coords | undefined =
    points[points.length - 1]?.pos ?? (plan.latitude !== null && plan.longitude !== null ? [plan.latitude, plan.longitude] : undefined);

  async function rejoindre(tente: PosteCommandement) {
    if (!(await confirmer(t("pc.confirmJoin")))) return;
    setPending(true);
    try {
      await posteActions.rejoindre(tente.id);
      notify(t("pc.done.join"));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="pc-postes">
      <p className="pro-sub">{t("pc.aide")}</p>
      <div className={`${space}-actions`}>
        {d.peut_installer && (
          <button type="button" className={btn(space, "primary")} onClick={() => setDialogue({ quoi: "installer" })}>
            {t("pc.install")}
          </button>
        )}
        {d.peut_poste_fixe && (
          <button type="button" className={btn(space)} onClick={() => setDialogue({ quoi: "fixe" })}>
            {t(fixe?.ouvert ? "pc.fixeBtnChanger" : "pc.fixeBtn")}
          </button>
        )}
      </div>

      {sansCarte && visibles.length > 0 && <p className="pro-sub">{t("pc.surLaCarte")}</p>}
      {!sansCarte && visibles.length > 0 && (
        <>
          <div className="map-legend-row">
            <Legend items={[...legendePostes(t), ...(trace ? [{ color: COULEUR_TRACE, label: t("pc.legend.trace") }] : [])]} />
            <label className="zr-retired-toggle">
              <input type="checkbox" checked={trace} onChange={(e) => setTrace(e.target.checked)} /> {t("pc.showTrace")}
            </label>
          </div>
          <ProMap points={points} height={260} center={centre} zoom={13} fit />
        </>
      )}

      {ouvertes.length === 0 && <Empty>{t("pc.none")}</Empty>}
      {ouvertes.map((tente) => (
        <article key={tente.id} className="pro-callout">
          <strong>{t("pc.tente", { lieu: tc(tente.territoire_nom) })}</strong>{" "}
          {d.dans_tente === tente.id && <Badge tone="info">{t("pc.inTente")}</Badge>}
          <PosteDetails poste={tente} t={t} tc={tc} />
          <div className={`${space}-actions`}>
            {tente.actions.rejoindre && (
              <button type="button" className={btn(space, "primary", true)} disabled={pending} onClick={() => void rejoindre(tente)}>
                {t("pc.join")}
              </button>
            )}
            {tente.actions.quitter && (
              <button type="button" className={btn(space, "soft", true)} onClick={() => setDialogue({ quoi: "quitter", tente })}>
                {t("pc.leave")}
              </button>
            )}
            {tente.actions.gerer && (
              <>
                <button type="button" className={btn(space, "soft", true)} onClick={() => setDialogue({ quoi: "deplacer", tente })}>
                  {t("pc.move")}
                </button>
                <button type="button" className={btn(space, "danger", true)} onClick={() => setDialogue({ quoi: "fermer", tente })}>
                  {t("pc.close")}
                </button>
              </>
            )}
          </div>
        </article>
      ))}

      <article className="pro-callout">
        <strong>{t("pc.fixe")}</strong>
        {fixe ? <PosteDetails poste={fixe} t={t} tc={tc} /> : <p className="pro-sub">{t("pc.noFixe")}</p>}
        {d.pcf.length > 0 && (
          <details className="pro-plus">
            <summary>{t("pc.pcfAttendus", { n: d.pcf.length })}</summary>
            <ul className="pro-list">
              {d.pcf.map((p) => (
                <li key={`${p.module_numero}-${p.nom}`}>
                  <strong>{p.nom}</strong> — {tc(p.fonction)}
                </li>
              ))}
            </ul>
          </details>
        )}
      </article>

      {fermees.map((tente) => (
        <details key={tente.id} className="pro-plus">
          <summary>
            {t("pc.tente", { lieu: tc(tente.territoire_nom) })} · <Badge tone="neutral">{t("pc.closed")}</Badge>
          </summary>
          <PosteDetails poste={tente} t={t} tc={tc} />
        </details>
      ))}

      {dialogue?.quoi === "installer" && (
        <PositionDialog
          titre={t("pc.dialog.install")}
          codes={EMPLACEMENTS_TENTE}
          prefixe="pc.e."
          libelleCodes={t("pc.emplacement")}
          accord={d.accord_position}
          centre={centre}
          onClose={() => setDialogue(null)}
          envoyer={async (pos, code, precision) => {
            await posteActions.installer(plan.id, pos, code as (typeof EMPLACEMENTS_TENTE)[number], precision);
            notify(t("pc.done.install"));
          }}
        />
      )}
      {dialogue?.quoi === "deplacer" && (
        <PositionDialog
          titre={t("pc.dialog.move")}
          codes={MOTIFS_DEPLACEMENT}
          prefixe="pc.m."
          libelleCodes={t("pc.motif")}
          accord={d.accord_position}
          centre={[dialogue.tente.latitude, dialogue.tente.longitude]}
          onClose={() => setDialogue(null)}
          envoyer={async (pos, code, precision) => {
            await posteActions.deplacer(dialogue.tente.id, pos, code as (typeof MOTIFS_DEPLACEMENT)[number], precision);
            notify(t("pc.done.move"));
          }}
        />
      )}
      {dialogue?.quoi === "fixe" && (
        <PosteFixeDialog
          lieux={d.lieux_fixes}
          actuel={fixe?.ouvert ? fixe.emplacement_code : null}
          onClose={() => setDialogue(null)}
          envoyer={async (lieu, motif, precision) => {
            await posteActions.posteFixe(plan.id, lieu, motif, precision);
            notify(t("pc.done.fixe"));
          }}
        />
      )}
      {dialogue?.quoi === "fermer" && (
        <MotifDialog
          titre={t("pc.dialog.close")}
          codes={MOTIFS_FERMETURE}
          danger
          onClose={() => setDialogue(null)}
          envoyer={async (code, precision) => {
            await posteActions.fermer(dialogue.tente.id, code as (typeof MOTIFS_FERMETURE)[number], precision);
            notify(t("pc.done.close"));
          }}
        />
      )}
      {dialogue?.quoi === "quitter" && (
        <MotifDialog
          titre={t("pc.dialog.leave")}
          codes={MOTIFS_DEPART}
          onClose={() => setDialogue(null)}
          envoyer={async (code, precision) => {
            await posteActions.quitter(dialogue.tente.id, code as (typeof MOTIFS_DEPART)[number], precision);
            notify(t("pc.done.leave"));
          }}
        />
      )}
    </div>
  );
}

/** Emplacement, position actuelle, présents, historique des positions et des présences (repliables). */
function PosteDetails({ poste, t, tc }: { poste: PosteCommandement; t: Traduire; tc: (s: string) => string }) {
  const { lang } = useI18n();
  const ici = presents(poste);
  const actuelle = poste.historique[0];
  return (
    <div className="pc-poste">
      <p className="pro-sub">
        {t(`pc.e.${poste.emplacement_code}`)}
        {poste.emplacement_precision && ` — ${poste.emplacement_precision}`} ·{" "}
        {sourceTexte(t, poste.source, poste.precision_m)} ·{" "}
        {t("pc.since", { date: formatDateTime(actuelle?.cree_le ?? poste.installe_le, lang) })}
        {actuelle && ` · ${t("pc.by", { qui: tc(actuelle.auteur) })}`}
      </p>
      {!poste.ouvert && poste.ferme_le && (
        <p className="pro-sub">
          {t("pc.closedOn", {
            date: formatDateTime(poste.ferme_le, lang),
            motif: t(`pc.m.${poste.motif_fermeture_code ?? "autre"}`),
          })}
        </p>
      )}
      {poste.nature === "tente" && ici.length > 0 && (
        <ul className="pro-list">
          {ici.map((p) => (
            <li key={p.id}>
              <strong>{p.nom}</strong> — {tc(p.fonction)}
              {p.role_pco && ` · ${t(`pc.role.${p.role_pco}`)}`} · {t("pc.arrive", { date: formatDateTime(p.arrivee_le, lang) })}
            </li>
          ))}
        </ul>
      )}
      <details className="pro-plus">
        <summary>{t("pc.history", { n: poste.historique.length })}</summary>
        <ol className="pro-list">
          {poste.historique.map((h, i) => (
            <li key={`${h.cree_le}-${i}`}>
              {formatDateTime(h.cree_le, lang)} — {t(`pc.m.${h.motif_code}`)} · {sourceTexte(t, h.source, h.precision_m)} ·{" "}
              {t("pc.by", { qui: tc(h.auteur) })}
            </li>
          ))}
        </ol>
      </details>
      {poste.nature === "tente" && poste.presences.some((p) => p.depart_le) && (
        <details className="pro-plus">
          <summary>{t("pc.presHistory", { n: poste.presences.length })}</summary>
          <ul className="pro-list">
            {poste.presences.map((p) => (
              <li key={p.id}>
                {tc(p.fonction)} · {t("pc.arrive", { date: formatDateTime(p.arrivee_le, lang) })}
                {p.depart_le &&
                  ` · ${t("pc.left", {
                    date: formatDateTime(p.depart_le, lang),
                    motif: t(`pc.m.${p.motif_depart_code ?? "autre"}`),
                  })}`}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ dialogues */

/** Bloc d'accord de géolocalisation (révocable) : sans accord, aucune position GPS n'est lue. */
function AccordPosition({ accord }: { accord: boolean }) {
  const { t } = useI18n();
  const space = useSpace();
  const { fail } = useToast();
  const [pending, setPending] = useState(false);
  async function changer(valeur: boolean) {
    setPending(true);
    try {
      await posteActions.changerAccord(valeur);
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }
  return (
    <div className="pro-callout is-wide" role="group" aria-label={t("pc.accord.title")}>
      <strong>{t("pc.accord.title")}</strong>
      <p className="pro-sub">{accord ? t("pc.accord.on") : t("pc.accord.text")}</p>
      <button type="button" className={btn(space, accord ? "soft" : "primary", true)} disabled={pending} onClick={() => void changer(!accord)}>
        {t(accord ? "pc.accord.withdraw" : "pc.accord.give")}
      </button>
    </div>
  );
}

function PositionDialog({
  titre,
  codes,
  prefixe,
  libelleCodes,
  accord,
  centre,
  onClose,
  envoyer,
}: {
  titre: string;
  codes: readonly string[];
  prefixe: string;
  libelleCodes: string;
  accord: boolean;
  centre?: Coords;
  onClose: () => void;
  envoyer: (position: PositionSaisie, code: string, precision: string) => Promise<void>;
}) {
  const { t } = useI18n();
  const space = useSpace();
  const [mode, setMode] = useState<"gps" | "carte">(accord ? "gps" : "carte");
  const [position, setPosition] = useState<PositionSaisie | null>(null);
  const [lecture, setLecture] = useState(false);
  const [code, setCode] = useState("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function lireGps() {
    setLecture(true);
    setErreur(null);
    try {
      setPosition(await positionAppareil());
    } catch (err) {
      const cle = err instanceof Error ? err.message : "indisponible";
      setErreur(t(`pc.gps.err.${["refusee", "indisponible", "non_supportee"].includes(cle) ? cle : "indisponible"}`));
    } finally {
      setLecture(false);
    }
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!position) {
      setErreur(t("pc.err.position"));
      return;
    }
    const invalide = erreurMotifPoste(code, precision);
    if (invalide) {
      setErreur(invalide === "choisir" ? t("pc.err.choisir") : t("pc.err.preciser", { min: PRECISION_POSTE_MIN, max: PRECISION_POSTE_MAX }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await envoyer(position, code, precision.trim());
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  const choisi: MapPoint[] = position
    ? [{ id: "choisi", pos: [position.latitude, position.longitude], color: COULEUR_TENTE, size: 10, label: t("pc.where") }]
    : [];
  return (
    <Drawer
      title={titre}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="submit" form="poste-form" className={btn(space, "primary")} disabled={pending || lecture}>
            {pending ? t("sp.sending") : titre}
          </button>
        </div>
      }
    >
      <form id="poste-form" className="pro-form" onSubmit={submit} noValidate>
        <Field label={t("pc.where")} wide>
          <Chips<"gps" | "carte">
            label={t("pc.where")}
            value={mode}
            onChange={(m) => {
              setMode(m);
              setPosition(null);
            }}
            options={[
              { value: "gps", label: t("pc.useGps") },
              { value: "carte", label: t("pc.pickMap") },
            ]}
          />
        </Field>
        {mode === "gps" && <AccordPosition accord={accord} />}
        {mode === "gps" && accord && (
          <div className="is-wide">
            <button type="button" className={btn(space, "soft", true)} disabled={lecture} onClick={() => void lireGps()}>
              {lecture ? t("pc.gpsReading") : t("pc.useGps")}
            </button>
            {position?.source === "gps" && <p className="pro-sub">{t("pc.gpsRead", { m: position.precision_m ?? "?" })}</p>}
          </div>
        )}
        {mode === "carte" && (
          <div className="is-wide">
            <p className="pro-sub">{position ? t("pc.mapPicked") : t("pc.pickHint")}</p>
            <ProMap
              points={choisi}
              height={260}
              center={position ? [position.latitude, position.longitude] : centre}
              zoom={14}
              onPick={(pos) => setPosition({ latitude: pos[0], longitude: pos[1], source: "carte" })}
            />
          </div>
        )}
        <Field label={libelleCodes} wide>
          <Chips<string> label={libelleCodes} value={code} onChange={setCode} options={codes.map((c) => ({ value: c, label: t(`${prefixe}${c}`) }))} />
        </Field>
        <Field label={t(code === "autre" ? "pc.precisionAutre" : "pc.precision")} wide>
          <PhrasesRapides groupe="posteCommandement" value={precision} onChange={setPrecision} maxLength={PRECISION_POSTE_MAX} />
          <TexteDictable rows={2} maxLength={PRECISION_POSTE_MAX} value={precision} onChange={setPrecision} />
        </Field>
        {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      </form>
    </Drawer>
  );
}

/** Poste fixe des PCF : un lieu de la liste du territoire, montré sur la carte ; un motif en plus s'il change de place. */
function PosteFixeDialog({
  lieux,
  actuel,
  onClose,
  envoyer,
}: {
  lieux: LieuFixe[];
  actuel: string | null;
  onClose: () => void;
  envoyer: (lieu: EmplacementFixe, motif: MotifDeplacement | null, precision: string) => Promise<void>;
}) {
  const { t } = useI18n();
  const space = useSpace();
  const [code, setCode] = useState<EmplacementFixe | "">("");
  const [motif, setMotif] = useState<MotifDeplacement | "">("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const proposes = lieux.filter((l) => l.code !== actuel);
  const choisi = proposes.find((l) => l.code === code);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const invalide = !code ? "choisir" : actuel ? erreurMotifPoste(motif, precision) : null;
    if (invalide || !code) {
      setErreur(invalide === "preciser" ? t("pc.err.preciser", { min: PRECISION_POSTE_MIN, max: PRECISION_POSTE_MAX }) : t("pc.err.choisir"));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await envoyer(code, actuel && motif ? motif : null, precision.trim());
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("pc.dialog.fixe")}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="submit" form="poste-fixe-form" className={btn(space, "primary")} disabled={pending || proposes.length === 0}>
            {pending ? t("sp.sending") : t(actuel ? "pc.fixeBtnChanger" : "pc.fixeBtn")}
          </button>
        </div>
      }
    >
      <form id="poste-fixe-form" className="pro-form" onSubmit={submit} noValidate>
        <p className="pro-sub is-wide">{t("pc.dialog.fixeLead")}</p>
        {proposes.length === 0 && <p className="pro-sub is-wide">{t("pc.fixe.aucun")}</p>}
        <Field label={t("pc.fixe.lieu")} wide>
          <Chips<string>
            label={t("pc.fixe.lieu")}
            value={code}
            onChange={(c) => setCode(c as EmplacementFixe)}
            options={proposes.map((l) => ({ value: l.code, label: t(`pc.e.${l.code}`) }))}
          />
        </Field>
        {choisi && (
          <div className="is-wide">
            {choisi.source === "centre" && <p className="pro-sub">{t("pc.source.centre")}</p>}
            <ProMap
              key={choisi.code}
              points={[{ id: "fixe", pos: [choisi.latitude, choisi.longitude], color: COULEUR_FIXE, size: 10, label: t(`pc.e.${choisi.code}`) }]}
              height={220}
              center={[choisi.latitude, choisi.longitude]}
              zoom={15}
            />
          </div>
        )}
        {actuel && (
          <>
            <Field label={t("pc.motif")} wide>
              <Chips<string>
                label={t("pc.motif")}
                value={motif}
                onChange={(m) => setMotif(m as MotifDeplacement)}
                options={MOTIFS_DEPLACEMENT.map((m) => ({ value: m, label: t(`pc.m.${m}`) }))}
              />
            </Field>
            <Field label={t(motif === "autre" ? "pc.precisionAutre" : "pc.precision")} wide>
              <TexteDictable rows={2} maxLength={PRECISION_POSTE_MAX} value={precision} onChange={setPrecision} />
            </Field>
          </>
        )}
        {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      </form>
    </Drawer>
  );
}

function MotifDialog({
  titre,
  codes,
  danger = false,
  onClose,
  envoyer,
}: {
  titre: string;
  codes: readonly string[];
  danger?: boolean;
  onClose: () => void;
  envoyer: (code: string, precision: string) => Promise<void>;
}) {
  const { t } = useI18n();
  const space = useSpace();
  const [code, setCode] = useState("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const invalide = erreurMotifPoste(code, precision);
    if (invalide) {
      setErreur(invalide === "choisir" ? t("pc.err.choisir") : t("pc.err.preciser", { min: PRECISION_POSTE_MIN, max: PRECISION_POSTE_MAX }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await envoyer(code, precision.trim());
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={titre}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="submit" form="poste-motif-form" className={btn(space, danger ? "danger" : "primary")} disabled={pending}>
            {pending ? t("sp.sending") : titre}
          </button>
        </div>
      }
    >
      <form id="poste-motif-form" className="pro-form" onSubmit={submit} noValidate>
        <Field label={t("pc.motif")} wide>
          <Chips<string> label={t("pc.motif")} value={code} onChange={setCode} options={codes.map((c) => ({ value: c, label: t(`pc.m.${c}`) }))} />
        </Field>
        <Field label={t(code === "autre" ? "pc.precisionAutre" : "pc.precision")} wide>
          <TexteDictable rows={2} maxLength={PRECISION_POSTE_MAX} value={precision} onChange={setPrecision} />
        </Field>
        {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      </form>
    </Drawer>
  );
}
