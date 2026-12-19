// Suite, tâche 13 : bandeau du suivi en direct (personne en service) et carte du suivi d'un plan.

import { useEffect, useState } from "react";
import { useI18n } from "../../application/i18n";
import { useLiveAsync, useSuiviEnDirect } from "../../application/live";
import { useSuiviPosition } from "../../application/suiviGps";
import { errorMessage } from "../../application/useAsync";
import { suiviGpsApi } from "../../data/suiviGpsApi";
import type { User } from "../../domain/auth";
import type { Coords } from "../../domain/geo";
import type { Plan } from "../../domain/orsec";
import { ROLES_SUIVIS } from "../../domain/suiviGps";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { ilYa, legendeModules, pointsSuivi } from "./suiviGpsCarte";
import { Drawer, Empty, Legend, ProMap } from "./ui";
import { useToast } from "./useToast";

function useMaintenant(intervalMs = 30_000): number {
  const [maintenant, setMaintenant] = useState(() => Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setMaintenant(Date.now()), intervalMs);
    return () => window.clearInterval(id);
  }, [intervalMs]);
  return maintenant;
}

/* ---------------------------------------------------------------- bandeau de la personne en service */

export function BandeauSuivi({ user }: { user: User }) {
  const suivi = (ROLES_SUIVIS as readonly string[]).includes(user.role_code);
  const s = useSuiviPosition(user.id, suivi);
  const { t, tc } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const maintenant = useMaintenant();
  const [carte, setCarte] = useState(false);
  const [choix, setChoix] = useState<Coords | null>(null);
  if (!suivi || !s.etat?.en_service) return null;
  const plans = s.etat.plans;
  const exercice = plans.length > 0 && plans.every((p) => p.exercice);

  async function accord(valeur: boolean) {
    try {
      await s.changerAccord(valeur);
      notify(t(valeur ? "gps.done.accord" : "gps.done.retrait"));
    } catch (err) {
      fail(errorMessage(err));
    }
  }

  async function envoyerChoix() {
    if (!choix) return;
    await s.envoyerPoint(choix[0], choix[1]);
    setCarte(false);
    setChoix(null);
    notify(t("gps.done.point"));
  }

  return (
    <div className={`pro-banner ${exercice ? "tone-neutral" : "tone-info"} is-compact is-wide`} role="status">
      <span>
        {exercice ? `${t("gps.exercice")} ` : ""}
        {t("gps.banner", { plans: plans.map((p) => tc(p.libelle)).join(", ") })}{" "}
        {s.derniereEnvoi ? t("gps.derniere", { quand: ilYa(s.derniereEnvoi, maintenant, t) }) : t("gps.aucune")}
        {s.enAttente > 0 && ` ${t("gps.enAttente", { n: s.enAttente })}`}
        {s.etat.accord ? ` ${t("gps.gpsActif")}` : ` ${t("gps.sansAccord")}`}
      </span>
      {s.erreur === "gps_refuse" && <span> {t("gps.err.refuse")}</span>}
      {s.erreur === "gps_indisponible" && <span> {t("gps.err.indisponible")}</span>}
      {s.erreur === "refusee" && s.message && <span> {s.message}</span>}{" "}
      {s.etat.accord ? (
        <button type="button" className={btn(space)} onClick={() => accord(false)}>
          {t("gps.retirer")}
        </button>
      ) : (
        <>
          <button type="button" className={btn(space, "primary")} onClick={() => accord(true)}>
            {t("gps.donner")}
          </button>{" "}
          <button type="button" className={btn(space)} onClick={() => setCarte(true)}>
            {t("gps.choisir")}
          </button>
        </>
      )}
      <small className="pro-sub"> {t("gps.choixApp")}</small>
      {carte && (
        <Drawer
          title={t("gps.choisir")}
          onClose={() => setCarte(false)}
          footer={
            <button type="button" className={btn(space, "primary")} disabled={!choix} onClick={envoyerChoix}>
              {t("gps.envoyerPoint")}
            </button>
          }
        >
          <p className="pro-sub">{t("gps.choisirAide")}</p>
          <ProMap
            points={choix ? [{ id: "choix", pos: choix, color: "#2563eb", label: t("gps.moi") }] : []}
            height={320}
            zoom={13}
            center={choix ?? undefined}
            onPick={setChoix}
          />
        </Drawer>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- carte du suivi d'un plan */

/** `replie` (suite 10, tâche 72 : une seule carte ouverte par vue) : fermé au départ, carte dessinée seulement une fois
 *  ouvert (rien n'est chargé tant qu'on ne l'ouvre pas). */
export function SuiviEnDirect({ plan, replie = false }: { plan: Plan; replie?: boolean }) {
  const { t, tc, lang } = useI18n();
  const [ouvert, setOuvert] = useState(false);
  const space = useSpace();
  const { fail } = useToast();
  const etat = useLiveAsync(() => suiviGpsApi.lire(plan.id), [plan.id]);
  const d = etat.data;
  // Suite 2, tâche 14 : flux en temps réel de la tâche 7 ; interrogation toutes les 15 s en secours.
  useSuiviEnDirect(plan.etat === "declenche", etat.reload, (d?.rafraichissement_secondes ?? 15) * 1000);
  const maintenant = useMaintenant();
  if (etat.error) return null; // Compte sans droit de lecture : rien à montrer.
  const positions = d?.positions ?? [];

  async function telecharger(format: "csv" | "gpx") {
    try {
      await suiviGpsApi.telecharger(plan.id, format);
    } catch (err) {
      fail(errorMessage(err));
    }
  }

  return (
    <details
      className="pro-plus"
      open={replie ? ouvert : plan.etat === "declenche" && positions.length > 0}
      onToggle={replie ? (e) => setOuvert(e.currentTarget.open) : undefined}
    >
      <summary>{t("gps.summary", { n: positions.length })}</summary>
      {d && (
        <div className="pc-postes">
          <p className="pro-sub">{t(`gps.portee.${d.portee}`)}</p>
          {d.exercice && <p className="pro-banner tone-neutral is-compact">{t("gps.carteExercice")}</p>}
          {positions.length === 0 ? (
            <Empty>{d.traces_supprimees_le ? t("gps.supprimees", { date: formatDateTime(d.traces_supprimees_le, lang) }) : t("gps.vide")}</Empty>
          ) : (
            <>
              <div className="map-legend-row">
                <Legend items={legendeModules(positions, t, tc)} />
              </div>
              {(!replie || ouvert) && <ProMap points={pointsSuivi(positions, maintenant, t, tc)} height={300} zoom={13} fit />}
              <p className="pro-sub">{t("gps.lu", { quand: ilYa(d.lu_le, maintenant, t) })}</p>
            </>
          )}
          {d.peut_telecharger && (
            <div className={`${space}-actions`}>
              <button type="button" className={btn(space)} onClick={() => telecharger("csv")}>
                {t("gps.csv")}
              </button>
              <button type="button" className={btn(space)} onClick={() => telecharger("gpx")}>
                {t("gps.gpx")}
              </button>
            </div>
          )}
          <p className="pro-sub">{t("gps.conservation")}</p>
        </div>
      )}
    </details>
  );
}
