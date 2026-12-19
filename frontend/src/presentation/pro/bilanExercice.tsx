// Suite 9, tâche 65 : bilan d'un exercice terminé. La note est calculée par des règles côté serveur
// (exercices/notation.py) ; l'IA ne la calcule pas et ne la change pas. Chaque point perdu est expliqué.
// - L'autorité, le secrétaire général et le pilote voient tout : note globale, chaîne d'alerte, autorité, chaque
//   module, chronologie, commentaire écrit par des règles, relecture de l'IA (si l'autorité l'a demandée).
// - Le PCF et le PCO d'un module ne voient que la note de leur module (le serveur filtre).
// - Le pilote constate les actions que la machine ne voit pas (faites ou non), puis recalcule la note.

import { useState } from "react";
import {
  exerciceActions, useBilanExercice, useConstatsExercice,
} from "../../application/exercices";
import { useI18n } from "../../application/i18n";
import { errorMessage } from "../../application/useAsync";
import type { Exercice } from "../../domain/exercices";
import {
  selon, tonNote, type Constat, type Critere, type NoteChaine, type NoteModule,
} from "../../domain/noteExercice";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { Badge, Chips, Empty } from "./ui";
import { useToast } from "./useToast";

function Note({ note, sur = 20 }: { note: number; sur?: number }) {
  return <Badge tone={tonNote((note * 20) / sur)}>{`${note}/${sur}`}</Badge>;
}

function CritereVue({ c }: { c: Critere }) {
  const { lang } = useI18n();
  return (
    <li>
      <strong>{selon(lang, c.fr, c.ar)}</strong> : {c.points}/{c.max}
      {(c.note_fr || c.note_ar) && <span className="pro-sub"> · {selon(lang, c.note_fr, c.note_ar)}</span>}
      {c.pertes.length > 0 && (
        <ul className="pro-list">
          {c.pertes.map((p, i) => <li key={i}>−{p.points} : {selon(lang, p.fr, p.ar)}</li>)}
        </ul>
      )}
    </li>
  );
}

export function NoteModuleVue({ m }: { m: NoteModule }) {
  const { t, lang } = useI18n();
  return (
    <section className="pro-form" aria-label={selon(lang, m.fr, m.ar)}>
      <h4 className="op-h3">{t("ne.module", { n: m.module })} <Note note={m.note} /></h4>
      <ul className="pro-list">{m.criteres.map((c) => <CritereVue key={c.code} c={c} />)}</ul>
      {m.non_comptes.length > 0 && (
        <details className="pro-plus">
          <summary>{t("ne.nonComptes", { n: m.non_comptes.length })}</summary>
          <p className="pro-sub">{t("ne.nonComptesLead")}</p>
          <ul className="pro-list">{m.non_comptes.map((a) => <li key={a.code}>{selon(lang, a.fr, a.ar)}</li>)}</ul>
        </details>
      )}
    </section>
  );
}

function ChaineVue({ c }: { c: NoteChaine }) {
  const { t, lang } = useI18n();
  return (
    <section className="pro-form">
      <h4 className="op-h3">{t("ne.chaine")} <Note note={c.note} /></h4>
      <ul className="pro-list">
        {c.etapes.map((e) => (
          <li key={e.code}>
            <strong>{selon(lang, e.fr, e.ar)}</strong> :{" "}
            {e.minutes === null ? t("ne.pasFait") : t("ne.minutes", { n: e.minutes, ref: e.reference })}{" "}
            <span className="pro-sub">({e.points}/{e.max})</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Constats({ e, constats, onChange }: { e: Exercice; constats: Constat[]; onChange?: () => void }) {
  const { t, lang } = useI18n();
  const { notify, fail } = useToast();
  const [pending, setPending] = useState(false);
  if (constats.length === 0) return <Empty>{t("ne.constatsVide")}</Empty>;
  async function constater(code: string, fait: boolean) {
    setPending(true);
    try {
      await exerciceActions.constater(e.id, code, fait);
      notify(t("ne.constatEnregistre"));
      onChange?.();
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }
  return (
    <ul className="pro-list">
      {constats.map((c) => (
        <li key={c.code}>
          <div>
            {c.module === null ? t("ne.autorite") : t("ne.module", { n: c.module })} · {selon(lang, c.fr, c.ar)}
          </div>
          <Chips<string> label={selon(lang, c.fr, c.ar)} value={c.fait === null ? "" : c.fait ? "oui" : "non"}
            onChange={(v) => { if (!pending && v) void constater(c.code, v === "oui"); }}
            options={[{ value: "oui", label: t("ne.fait") }, { value: "non", label: t("ne.pasFaitConstat") }]} />
        </li>
      ))}
    </ul>
  );
}

/** Pendant l'exercice : le pilote constate les actions que la machine ne voit pas. */
export function ConstatsExercice({ e }: { e: Exercice }) {
  const { t } = useI18n();
  const [ouvert, setOuvert] = useState(false);
  const constats = useConstatsExercice(e.id, ouvert);
  return (
    <details className="pro-plus" open={ouvert} onToggle={(ev) => setOuvert((ev.currentTarget as HTMLDetailsElement).open)}>
      <summary>{t("ne.constats")}</summary>
      <p className="pro-sub">{t("ne.constatsLead")}</p>
      {constats.error && <p className="pro-banner tone-danger is-compact">{constats.error}</p>}
      {constats.data && <Constats e={e} constats={constats.data} onChange={constats.reload} />}
    </details>
  );
}

/** Exercice terminé : le bilan, chargé à l'ouverture. */
export function BilanExercice({ e }: { e: Exercice }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const [ouvert, setOuvert] = useState(false);
  const [pending, setPending] = useState(false);
  const vue = useBilanExercice(e.id, ouvert);
  const b = vue.data;

  async function recalculer() {
    setPending(true);
    try {
      await exerciceActions.recalculer(e.id);
      notify(t("ne.recalcule"));
      vue.reload?.();
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <details className="pro-plus" open={ouvert} onToggle={(ev) => setOuvert((ev.currentTarget as HTMLDetailsElement).open)}>
      <summary>{t("ne.titre")}</summary>
      {vue.error && <p className="pro-banner tone-danger is-compact">{vue.error}</p>}
      {ouvert && !b && !vue.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {b && (
        <div>
          <p className="pro-sub">{t("ne.lead")}</p>
          {b.global && (
            <p>
              <strong>{t("ne.globale")}</strong> <Note note={b.global.global.note} />{" "}
              <span className="pro-sub">
                {t("ne.parts", {
                  chaine: b.global.global.chaine, modules: b.global.global.modules, autorite: b.global.global.autorite,
                  pc: b.global.poids.note_poids_chaine, pm: b.global.poids.note_poids_modules,
                  pa: b.global.poids.note_poids_autorite,
                })}
              </span>
            </p>
          )}
          {(b.commentaire_fr || b.commentaire_ar) && (
            <p className="pro-callout">{selon(lang, b.commentaire_fr, b.commentaire_ar)}</p>
          )}
          {b.portee === "module" && <p className="pro-banner tone-info is-compact">{t("ne.seulModule", { n: b.module ?? "" })}</p>}
          {b.chaine && <ChaineVue c={b.chaine} />}
          {b.autorite && (
            <section className="pro-form">
              <h4 className="op-h3">{t("ne.autorite")} <Note note={b.autorite.note} /></h4>
              <ul className="pro-list">{b.autorite.criteres.map((c) => <CritereVue key={c.code} c={c} />)}</ul>
            </section>
          )}
          {b.modules.map((m) => <NoteModuleVue key={m.module} m={m} />)}
          {b.portee === "tout" && (
            <>
              <h4 className="op-h3">{t("ne.relectureIa")}</h4>
              {b.relecture_ia?.constats.length ? (
                <ul className="pro-list">
                  {b.relecture_ia.constats.map((c, i) => <li key={i}>{c.texte}</li>)}
                </ul>
              ) : (
                <p className="pro-sub">{t("ne.relectureIaVide")}</p>
              )}
              <details className="pro-plus">
                <summary>{t("ne.chronologie", { n: b.chronologie.length })}</summary>
                <ul className="pro-list">
                  {b.chronologie.map((c, i) => (
                    <li key={i}>
                      {formatDateTime(c.date, lang)} · {selon(lang, c.titre_fr, c.titre_ar)}
                      {c.acteur && <span className="pro-sub"> · {c.acteur}</span>}
                    </li>
                  ))}
                </ul>
              </details>
            </>
          )}
          {b.pilote && (
            <>
              <details className="pro-plus">
                <summary>{t("ne.constats")}</summary>
                <p className="pro-sub">{t("ne.constatsLead")}</p>
                <Constats e={e} constats={b.constats} />
              </details>
              <div className="pro-form__actions">
                <button type="button" className={btn(space, "soft", true)} disabled={pending} onClick={() => void recalculer()}>
                  {t("ne.recalculer")}
                </button>
              </div>
            </>
          )}
          <p className="pro-sub">
            {t("ne.version", { v: b.version, date: b.calculee_le ? formatDateTime(b.calculee_le, lang) : "—" })}
          </p>
        </div>
      )}
    </details>
  );
}
