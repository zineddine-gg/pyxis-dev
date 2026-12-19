// Suite 9, tâche 68 : le pilote prépare le scénario de l'exercice (généré pour cet exercice : type, territoire et
// modules du programme ; par règles si le service d'IA ne répond pas), le relit, le valide, puis le démarre : le
// signalement de départ d'exercice part à la Protection civile et les événements prévus partent ensuite à l'heure.
// Les joueurs ne voient jamais le scénario. Tout est un choix de l'application, à écrire dans un futur OC.

import { useState } from "react";
import { exerciceActions, useScenarioExercice } from "../../application/exercices";
import { useI18n } from "../../application/i18n";
import { useAsync, errorMessage } from "../../application/useAsync";
import { referentielApi } from "../../data/orsecApi";
import type { Exercice } from "../../domain/exercices";
import { tonInjection, type EvenementScenario } from "../../domain/scenarioExercice";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { Badge, Field } from "./ui";
import { useToast } from "./useToast";
import { useConfirmer } from "./useConfirmer";

function LigneEvenement({ ev }: { ev: EvenementScenario }) {
  const { t, lang } = useI18n();
  const quand = ev.phase === "urgence" ? t("sc.apresDemarrage", { n: ev.minutes }) : t("sc.apresReleve", { n: ev.minutes });
  const detail = ev.parametres.reseau ? t(`sc.reseau.${ev.parametres.reseau}`)
    : ev.parametres.motif ? t(`sc.motif.${ev.parametres.motif}`) : "";
  return (
    <li>
      <strong>{lang === "ar" ? ev.nature_ar : ev.nature_fr}</strong>{detail && ` · ${detail}`} · {quand}{" "}
      <Badge tone={tonInjection(ev.statut)}>{t(`sc.statut.${ev.statut}`)}</Badge>
      {ev.heure_prevue && ev.statut === "prevue" && (
        <span className="pro-sub"> · {t("sc.prevuA", { date: formatDateTime(ev.heure_prevue, lang) })}</span>
      )}
      {ev.statut === "echec" && ev.raison && <span className="pro-sub"> · {ev.raison}</span>}
    </li>
  );
}

export function ScenarioExercice({ e }: { e: Exercice }) {
  const confirmer = useConfirmer();
  const { t, tc, lang } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const [ouvert, setOuvert] = useState(false);
  const [pending, setPending] = useState(false);
  const vue = useScenarioExercice(e.id, ouvert);
  const communes = useAsync(
    () => (ouvert && e.territoire_niveau !== "commune" ? referentielApi.territoires("commune", e.territoire_id)
      : Promise.resolve([])),
    [ouvert, e.territoire_id, e.territoire_niveau],
  );
  const [commune, setCommune] = useState("");
  const sc = vue.data;
  const demarre = Boolean(sc?.demarre_le);
  const peutDemarrer = sc?.statut === "valide" && !demarre && e.statut === "lance" && e.en_cours;

  async function agir(action: () => Promise<unknown>, ok: string) {
    setPending(true);
    try {
      await action();
      notify(t(ok));
      vue.reload?.();
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  const urgence = sc?.evenements.filter((x) => x.phase === "urgence") ?? [];
  const releve = sc?.evenements.filter((x) => x.phase === "rehabilitation") ?? [];
  const communeRequise = e.territoire_niveau !== "commune";

  return (
    <details className="pro-plus" open={ouvert} onToggle={(ev) => setOuvert((ev.currentTarget as HTMLDetailsElement).open)}>
      <summary>{t("sc.titre")}</summary>
      <p className="pro-sub">{t("sc.lead")}</p>
      {vue.error && <p className="pro-banner tone-danger is-compact">{vue.error}</p>}
      {ouvert && sc === null && !vue.error && <p className="pro-sub">{t("sc.aucun")}</p>}
      {sc && (
        <div>
          <p>
            <Badge tone={sc.statut === "valide" ? "success" : sc.statut === "rejete" ? "neutral" : "info"}>
              {t(`sc.etat.${sc.statut}`)}
            </Badge>{" "}
            {t(sc.source === "ia" ? "sc.sourceIa" : "sc.sourceRegles")}
          </p>
          {sc.resume_ia.titre && <p className="pro-sub">{t("sc.resumeIa", { titre: sc.resume_ia.titre })}</p>}
          <p className="pro-sub">
            {t("sc.modules", { urgence: (sc.modules_cibles.urgence ?? []).join(", "),
              releve: (sc.modules_cibles.rehabilitation ?? []).join(", ") })}
          </p>
          {sc.modules_retires.length > 0 && (
            <p className="pro-sub">{t("sc.retires", { liste: sc.modules_retires.join(", ") })}</p>
          )}
          {sc.etapes_ecartees > 0 && <p className="pro-sub">{t("sc.ecartees", { n: sc.etapes_ecartees })}</p>}
          <h4 className="op-h3">{t("sc.urgence")}</h4>
          <ul className="pro-list">
            <li><strong>{t("sc.depart")}</strong> · {t("sc.departLead")}</li>
            {urgence.map((x) => <LigneEvenement key={`u${x.ordre}`} ev={x} />)}
          </ul>
          <h4 className="op-h3">{t("sc.releve")}</h4>
          {releve.length ? (
            <ul className="pro-list">{releve.map((x) => <LigneEvenement key={`r${x.ordre}`} ev={x} />)}</ul>
          ) : (
            <p className="pro-sub">{t("sc.releveVide")}</p>
          )}
          {demarre && sc.demarre_le && (
            <p className="pro-banner tone-info is-compact">
              {t("sc.demarreLe", { date: formatDateTime(sc.demarre_le, lang) })}
            </p>
          )}
        </div>
      )}
      {sc?.statut === "brouillon" && !demarre && communeRequise && (
        <Field label={t("sc.commune")}>
          <select className="pro-input" value={commune} onChange={(ev) => setCommune(ev.target.value)}>
            <option value="">—</option>
            {(communes.data ?? []).map((c) => <option key={c.id} value={c.id}>{tc(c.nom)}</option>)}
          </select>
        </Field>
      )}
      <div className="pro-form__actions">
        {!demarre && (
          <button type="button" className={btn(space, sc ? "soft" : "primary", true)} disabled={pending}
            onClick={() => void agir(() => exerciceActions.genererScenario(e.id, lang), "sc.genere")}>
            {t(sc ? "sc.regenerer" : "sc.generer")}
          </button>
        )}
        {sc?.statut === "brouillon" && !demarre && (
          <>
            <button type="button" className={btn(space, "primary", true)} disabled={pending || (communeRequise && !commune)}
              onClick={() => void agir(() => exerciceActions.validerScenario(e.id, true, commune ? Number(commune) : null),
                "sc.valide")}>
              {t("sc.valider")}
            </button>
            <button type="button" className={btn(space, "soft", true)} disabled={pending}
              onClick={() => void agir(() => exerciceActions.validerScenario(e.id, false, null), "sc.rejete")}>
              {t("sc.rejeter")}
            </button>
          </>
        )}
        {sc?.statut === "valide" && !demarre && (
          <button type="button" className={btn(space, "primary", true)} disabled={pending || !peutDemarrer}
            title={peutDemarrer ? undefined : t("sc.lancerDabord")}
            onClick={async () => {
              if (await confirmer(t("sc.demarrerConfirm"))) void agir(() => exerciceActions.demarrer(e.id), "sc.demarre");
            }}>
            {t("sc.demarrer")}
          </button>
        )}
      </div>
      {sc?.statut === "valide" && !demarre && !peutDemarrer && <p className="pro-sub">{t("sc.lancerDabord")}</p>}
    </details>
  );
}
