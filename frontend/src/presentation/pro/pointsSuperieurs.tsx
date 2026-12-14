// Points de situation au niveau supérieur (OC-13 C5, D41 ; RG-O18, RG-O19) : composants partagés par l'écran
// « Points de situation au niveau supérieur » et l'onglet « Niveau supérieur » du suivi d'un plan.
// - Rien à saisir : le point part tout seul (changement de phase, puis intervalle fixe) et reprend le bilan des modules.
// - Le wali voit les points reçus des plans communaux (et ceux envoyés en son nom au ministre) ; le président de l'APC
//   voit ce qui a été envoyé en son nom ; le ministre ce qu'il reçoit des plans de wilaya.
// - L'autorité du plan peut envoyer un point de plus : motif prédéfini, phrases toutes prêtes et précision dictée.
// - Sans compte du destinataire (aucun compte n'est inventé), le point est « à transmettre » : téléchargement PDF.
// Le serveur vérifie les droits ; l'écran n'affiche que ce qu'il permet (`peut_envoyer`).

import { useState, type FormEvent, type ReactNode } from "react";
import { useI18n } from "../../application/i18n";
import { pointsSuperieursActions, usePointSuperieur, usePointsSuperieursDuPlan } from "../../application/pointsSuperieurs";
import { errorMessage } from "../../application/useAsync";
import type { Plan } from "../../domain/orsec";
import {
  MOTIFS_POINT_SUPERIEUR,
  PRECISION_POINT_SUP_MAX,
  PRECISION_POINT_SUP_MIN,
  precisionPointValide,
  territoiresDuPoint,
  type ContenuPointSuperieur,
  type MotifPointSuperieur,
  type PointSuperieur,
} from "../../domain/pointsSuperieurs";
import { CHIFFRES } from "../../domain/suiviPlan";
import PhrasesRapides from "../components/PhrasesRapides";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { ErreurChargement } from "./suiviPlan";
import { useToast } from "./useToast";
import { Badge, Chips, Dl, Drawer, Empty, Field, Kpi, KpiRow, ProMap, type MapPoint } from "./ui";
import { MAP_COLORS } from "../couleurs";
import "./suivi.css";

type Traduire = (key: string, vars?: Record<string, string | number>) => string;

/** « 6 h », « 1 h 30 », « 45 min ». */
function dureeTexte(t: Traduire, minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (!h) return t("psup.dur.m", { m });
  return m ? t("psup.dur.hm", { h, m: String(m).padStart(2, "0") }) : t("psup.dur.h", { h });
}

/** Destinataire dans la langue de l'écran (le serveur donne le niveau et le nom de la wilaya, sans le figer en
 *  français) ; repli sur le libellé du serveur pour une réponse plus ancienne. */
function destinataireTexte(
  t: Traduire,
  d: { destinataire_niveau: string | null; destinataire: string | null; destinataire_territoire?: string | null },
): string {
  if (d.destinataire_niveau === "national") return t("psup.dest.national");
  if (d.destinataire_niveau === "wilaya")
    return d.destinataire_territoire ? t("psup.dest.wali", { t: d.destinataire_territoire }) : t("psup.dest.waliSeul");
  return d.destinataire ?? "";
}

function phaseTexte(t: Traduire, p: PointSuperieur): string {
  const phase = t(`psup.phase.${p.phase}`);
  return p.origine === "phase" && p.phase_precedente ? `${t(`psup.phase.${p.phase_precedente}`)} → ${phase}` : phase;
}

/** Bouton de téléchargement du document PDF. */
function Telecharger({ point }: { point: PointSuperieur }) {
  const { t } = useI18n();
  const space = useSpace();
  const { fail } = useToast();
  return (
    <button
      type="button"
      className={btn(space, point.a_transmettre ? "primary" : "soft", true)}
      onClick={() => pointsSuperieursActions.telecharger(point.id, point.reference).catch((e) => fail(errorMessage(e) || t("psup.downloadFailed")))}
    >
      {t("psup.download")}
    </button>
  );
}

/* ---------------------------------------------------------------- liste */

export function ListePointsSuperieurs({ points, onOpen, avecPlan = true }: { points: PointSuperieur[]; onOpen: (id: number) => void; avecPlan?: boolean }) {
  const { t, lang } = useI18n();
  return (
    <ul className="op-list">
      {points.map((p) => {
        const pc = p.contenu.protection_civile;
        return (
          <li key={p.id}>
            <button type="button" className={`op-row grav-${p.a_transmettre ? 3 : pc && pc.deces > 0 ? 4 : 1}`} onClick={() => onOpen(p.id)}>
              <span className="op-row__main">
                <span className="op-row__ref">
                  {p.reference}
                  {avecPlan && ` · ${p.plan.libelle}`}
                </span>
                <strong>
                  {t(`psup.origine.${p.origine}`)} · {phaseTexte(t, p)}
                </strong>
                <span className="op-row__desc">
                  {pc
                    ? `${t("psup.pc")} : ${CHIFFRES.map((c) => `${pc[c]} ${t(`sp.chiffre.${c}`).toLowerCase()}`).join(", ")}`
                    : t("psup.pcNone")}
                </span>
                <span className="op-row__meta">
                  {formatDateTime(p.cree_le, lang)} · {t("psup.f.to")} : {destinataireTexte(t, p)}
                  {p.motif_code && ` · ${t(`psup.motif.${p.motif_code}`)}`}
                </span>
              </span>
              <span className="op-row__side">
                {p.plan.exercice && <Badge tone="info">{t("psup.exercise")}</Badge>}
                <Badge tone={p.sens === "recu" ? "info" : "neutral"}>{t(`psup.sens.${p.sens}`)}</Badge>
                {p.a_transmettre && <Badge tone="warning">{t("psup.toTransmit")}</Badge>}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/* ---------------------------------------------------------------- carte */

/** Territoires qui ont rendu compte (sinon le territoire du plan), colorés selon la gravité. */
function CartePoint({ contenu }: { contenu: ContenuPointSuperieur }) {
  const { t } = useI18n();
  const territoires = territoiresDuPoint(contenu);
  if (territoires.length === 0) return null;
  const points: MapPoint[] = territoires.map((x) => ({
    id: `t-${x.id}`,
    pos: x.pos,
    color: x.deces > 0 ? MAP_COLORS.danger : x.blesses > 0 ? MAP_COLORS.warning : MAP_COLORS.info,
    label: x.nom,
    sub: x.modules.length ? t("psup.map.sub", { m: x.modules.join(", "), d: x.deces, b: x.blesses }) : t("psup.map.plan"),
    size: 10,
  }));
  return (
    <details className="pro-plus" open>
      <summary>{t("psup.map", { n: territoires.filter((x) => x.modules.length).length })}</summary>
      <ProMap points={points} height={240} fit center={points[0].pos} zoom={11} />
    </details>
  );
}

/* ---------------------------------------------------------------- détail */

export function PointSuperieurDrawer({ id, onClose }: { id: number; onClose: () => void }) {
  const { t } = useI18n();
  const detail = usePointSuperieur(id);
  const p = detail.data;
  return (
    <Drawer title={p ? `${p.reference} · ${p.plan.libelle}` : t("psup.title")} onClose={onClose}>
      {detail.error && <ErreurChargement message={detail.error} onReload={detail.reload} />}
      {!p && !detail.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {p && <PointSuperieurDetail point={p} />}
    </Drawer>
  );
}

export function PointSuperieurDetail({ point: p }: { point: PointSuperieur }) {
  const { t, lang } = useI18n();
  const c = p.contenu;
  const pc = c.protection_civile;
  const date = (d: string | null) => (d ? formatDateTime(d, lang) : "—");
  const nomModule = (nom: string, arabe: string | undefined) => (lang === "ar" && arabe ? arabe : nom);
  // Nom arabe d'un module visé par un besoin : figé dans le point, sinon repris des modules du point (contenu ancien).
  const arabeDe = (numero: number, fige?: string) =>
    fige ||
    c.modules_mobilises.find((m) => m.numero === numero)?.nom_arabe ||
    [...c.derniers_points, ...(pc ? [pc] : [])].find((x) => x.module_numero === numero)?.module_nom_arabe ||
    "";
  // Type de catastrophe : libellé traduit en arabe, celui du serveur en français.
  const typeTexte = lang === "ar" ? t(`zr.type.${c.plan.type_code}`) : c.plan.type_libelle;

  const faits: [string, ReactNode][] = [
    [t("psup.f.plan"), `${c.plan.reference} · ${c.plan.libelle}`],
    [t("psup.f.to"), destinataireTexte(t, p)],
    [t("psup.f.date"), date(p.cree_le)],
    [t("psup.f.origin"), t(`psup.origine.${p.origine}`)],
    [t("psup.f.phase"), phaseTexte(t, p)],
    [t("psup.f.by"), p.envoye_par ?? (c.emetteur ? `${c.emetteur} · ${t("psup.f.auto")}` : t("psup.f.auto"))],
    ...(p.motif_code
      ? ([[t("psup.f.reason"), <span key="motif" className="suivi-texte">{[t(`psup.motif.${p.motif_code}`), p.precision].filter(Boolean).join(" : ")}</span>]] as [string, ReactNode][])
      : []),
    [t("psup.f.type"), `${c.plan.type_code} · ${typeTexte}`],
    [t("psup.f.declared"), date(c.plan.declenche_le)],
    ...(c.plan.plan_englobant ? ([[t("psup.f.attached"), c.plan.plan_englobant.libelle]] as [string, ReactNode][]) : []),
    ...(c.plan.plans_englobes.length
      ? ([[t("psup.f.included"), c.plan.plans_englobes.map((e) => `${e.libelle} (${t(`psup.phase.${e.phase}`)})`).join(", ")]] as [string, ReactNode][])
      : []),
  ];

  return (
    <div className="op-drawer suivi-detail">
      <div className="op-drawer__badges">
        <Badge tone={p.sens === "recu" ? "info" : "neutral"}>{t(`psup.sens.${p.sens}`)}</Badge>
        <Badge tone="neutral">{t(`psup.origine.${p.origine}`)}</Badge>
        {c.plan.exercice && <Badge tone="info">{t("psup.exercise")}</Badge>}
        {p.a_transmettre && <Badge tone="warning">{t("psup.toTransmit")}</Badge>}
      </div>
      {p.a_transmettre && (
        <div className="pro-banner tone-warning is-compact" role="status">
          <span>{t("psup.toTransmitBanner")}</span>
        </div>
      )}
      <div className="s3-actions">
        <Telecharger point={p} />
      </div>
      <Dl items={faits} />

      <h4>{t("psup.pc")}</h4>
      {pc ? (
        <>
          <p className="pro-sub">{t("psup.pcAt", { date: date(pc.cree_le), t: pc.territoire })}</p>
          <KpiRow>
            {CHIFFRES.map((ch) => (
              <Kpi key={ch} label={t(`sp.chiffre.${ch}`)} value={pc[ch]} tone={ch === "deces" && pc[ch] > 0 ? "danger" : "neutral"} />
            ))}
          </KpiRow>
        </>
      ) : (
        <Empty>{t("psup.pcNone")}</Empty>
      )}
      {c.retard_minutes ? (
        <p className="pro-banner tone-danger is-compact" role="status">
          {t("psup.late", { n: c.retard_minutes, i: c.intervalle_points_minutes })}
        </p>
      ) : null}

      <CartePoint contenu={c} />

      <h4>{t("psup.modules.title")}</h4>
      {c.derniers_points.length === 0 ? (
        <Empty>{t("psup.modules.none")}</Empty>
      ) : (
        <div className="rc-table-wrap">
          <table className="rc-table">
            <caption className="suivi-sr">{t("psup.modules.title")}</caption>
            <thead>
              <tr>
                <th scope="col">{t("sp.module")}</th>
                <th scope="col">{t("sp.date")}</th>
                {CHIFFRES.map((ch) => (
                  <th key={ch} scope="col">{t(`sp.chiffre.${ch}`)}</th>
                ))}
                <th scope="col">{t("psup.modules.engaged")}</th>
              </tr>
            </thead>
            <tbody>
              {c.derniers_points.map((x) => (
                <tr key={`${x.module_numero}-${x.territoire_id}`}>
                  <td>
                    <strong>{x.module_numero}.</strong> {nomModule(x.module_nom, x.module_nom_arabe)}
                    <small className="pro-sub"> · {x.territoire}</small>
                  </td>
                  <td>{date(x.cree_le)}</td>
                  {CHIFFRES.map((ch) => (
                    <td key={ch}>{x[ch]}</td>
                  ))}
                  <td>{x.moyens.length ? x.moyens.map((m) => `${m.quantite} × ${m.libelle}`).join(", ") : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <h4>{t("psup.needs.title")}</h4>
      {c.besoins.length === 0 ? (
        <Empty>{t("psup.needs.none")}</Empty>
      ) : (
        <ul className="op-journal">
          {c.besoins.map((b) => (
            <li key={b.module_numero}>
              <span>
                <strong>{b.module_numero}</strong> · {nomModule(b.module_nom, arabeDe(b.module_numero, b.module_nom_arabe))} —{" "}
                {t("psup.needs.from", { n: b.demandeurs.join(", ") })}
                {b.missions.length > 0 && (
                  <ul>
                    {b.missions.map((m) => (
                      <li key={m}>{m}</li>
                    ))}
                  </ul>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}

      <h4>{t("psup.f.modules")}</h4>
      <div className="op-drawer__badges">
        {c.modules_mobilises.map((m) => (
          <Badge key={m.numero} tone={m.supplementaire ? "warning" : "neutral"}>
            {m.numero}. {nomModule(m.nom, m.nom_arabe)}
            {m.supplementaire && ` (${t("psup.supp")})`}
            {m.etat === "attente" && ` (${t("psup.attente")})`}
          </Badge>
        ))}
      </div>
      <p className="pro-sub">{t("psup.noNames")}</p>
    </div>
  );
}

/* ---------------------------------------------------------------- envoi par l'autorité du plan */

function EnvoiPointSuperieur({ planId, ecart, onDone }: { planId: number; ecart: number; onDone: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [motif, setMotif] = useState<MotifPointSuperieur | "">("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(ev: FormEvent) {
    ev.preventDefault();
    if (!motif || !precisionPointValide(motif, precision)) {
      setErreur(t("psup.send.err", { min: PRECISION_POINT_SUP_MIN, max: PRECISION_POINT_SUP_MAX }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await pointsSuperieursActions.envoyer(planId, motif, precision.trim());
      notify(t("psup.send.ok"));
      onDone();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form pro-callout" onSubmit={submit} noValidate>
      <strong className="is-wide">{t("psup.send.title")}</strong>
      <p className="pro-sub is-wide">{t("psup.send.hint", { n: ecart })}</p>
      <Field label={t("psup.send.reason")} wide>
        <Chips<MotifPointSuperieur | "">
          label={t("psup.send.reason")}
          value={motif}
          onChange={setMotif}
          options={MOTIFS_POINT_SUPERIEUR.map((m) => ({ value: m, label: t(`psup.motif.${m}`) }))}
        />
      </Field>
      <Field label={t("psup.send.precision")} hint={t("psup.send.precisionHint", { min: PRECISION_POINT_SUP_MIN, max: PRECISION_POINT_SUP_MAX })} wide>
        <PhrasesRapides groupe="pointSuperieur" value={precision} onChange={setPrecision} maxLength={PRECISION_POINT_SUP_MAX} />
        <TexteDictable rows={2} maxLength={PRECISION_POINT_SUP_MAX} value={precision} onChange={setPrecision} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "primary")} disabled={pending || !motif}>
          {pending ? t("psup.send.sending") : t("psup.send.do")}
        </button>
        <button type="button" className={btn(space, "soft")} onClick={onDone}>
          {t("common.cancel")}
        </button>
      </div>
    </form>
  );
}

/* ---------------------------------------------------------------- onglet du suivi d'un plan */

export function PointsSuperieursPlanVue({ plan }: { plan: Plan }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const etat = usePointsSuperieursDuPlan(plan.id);
  const [ouvert, setOuvert] = useState<number | null>(null);
  const [envoi, setEnvoi] = useState(false);
  const e = etat.data;
  if (etat.error) return <ErreurChargement message={etat.error} onReload={etat.reload} />;
  if (!e) return <p className="pro-sub">{t("s3.loading")}</p>;

  return (
    <>
      <p className="pro-sub">{t("psup.choice", { d: dureeTexte(t, e.intervalle_minutes) })}</p>
      {e.destinataire ? (
        <p className="pro-sub">
          {t("psup.tab.to", { d: destinataireTexte(t, e) })}{" "}
          {e.dernier_le ? t("psup.tab.last", { date: formatDateTime(e.dernier_le, lang) }) : t("psup.tab.none")}{" "}
          {e.prochain_le
            ? t("psup.tab.next", { date: formatDateTime(e.prochain_le, lang), d: dureeTexte(t, e.intervalle_minutes) })
            : !e.plan.actif && t("psup.tab.levee")}
        </p>
      ) : (
        <p className="pro-sub">{t("psup.tab.national")}</p>
      )}
      {e.sens === "envoye" && e.destinataire && e.comptes_destinataires === 0 && (
        <p className="pro-banner tone-warning is-compact" role="status">{t("psup.tab.noAccount", { d: destinataireTexte(t, e) })}</p>
      )}
      {e.sens === "recu" && <p className="pro-banner tone-info is-compact" role="status">{t("psup.tab.received")}</p>}
      {e.peut_envoyer &&
        (envoi ? (
          <EnvoiPointSuperieur planId={plan.id} ecart={e.ecart_minutes} onDone={() => setEnvoi(false)} />
        ) : (
          <div className="s3-actions">
            <button type="button" className={btn(space, "primary")} onClick={() => setEnvoi(true)}>
              {t("psup.send.open")}
            </button>
          </div>
        ))}
      {e.points.length === 0 ? (
        <Empty>{t("psup.tab.none")}</Empty>
      ) : (
        <ListePointsSuperieurs points={e.points} onOpen={setOuvert} avecPlan={false} />
      )}
      {ouvert && <PointSuperieurDrawer key={ouvert} id={ouvert} onClose={() => setOuvert(null)} />}
    </>
  );
}
