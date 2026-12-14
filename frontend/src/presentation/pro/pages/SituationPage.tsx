// Carte de situation (autorités ; rôles de module en lecture) : plans actifs en rouge, communes en alerte en orange,
// interventions en points. L'alerte d'une wilaya (niveau supérieur d'une commune sinistrée) est un bandeau : la
// colorier peindrait toutes ses communes, comme si elles étaient toutes en alerte. Le maire voit sa commune, le
// wali sa wilaya, le ministre tout.
// OC-12 C4 (D30) : les zones interdites d'accès sont toujours sur la carte, en violet (légende).
// OC-13 : un plan ouvert (?plan=) montre aux rôles de module son suivi en onglets (bilan pour le PCF, points de
// situation, main courante) et ses modules ; un lien de notification choisit l'onglet (?onglet=).

import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useZonesRisque } from "../../../application/sprint3";
import { useZonesSurveillance } from "../../../application/surveillance";
import { COULEUR_RISQUE } from "../../../domain/risques";
import { useAuth } from "../../../application/auth/useAuth";
import { useAlertesTerritoires, useEffectifs, useInterventions, usePlan, usePlansActifs, useTerritoires } from "../../../application/orsec";
import { BandeauxAlertesAutorite } from "../alertesAutorite";
import { useRafraichissement } from "../../../application/live";
import { useI18n } from "../../../application/i18n";
import { libellePlan, nomType } from "../../../application/libelles";
import TexteTraduisible from "../../components/TexteTraduisible";
import { useZonesInterdites } from "../../../application/interdictions";
import { couchesInterdites, legendeInterdite } from "../zonesInterdites";
import { can, conduitCrise, isAutorite } from "../../../domain/auth";
import { partagerAlertes, type Plan, type Territoire, type TerritoireRef } from "../../../domain/orsec";
import type { Coords } from "../../../domain/geo";
import { formatDateTime } from "../../format";
import { EffectifsTable } from "../orsecBits";
import { ongletSuivi, type OngletSuivi } from "../../../domain/suiviPlan";
import { ModulesMobilises, SuiviPlan } from "../suiviPlan";
import { PostesCommandement } from "../postesCommandement";
import { SuiviEnDirect } from "../suiviGps";
import { RegistreRequisitions } from "../requisitions";
import { legendePostes, pointsPostes } from "../postesCarte";
import { usePostesCarte } from "../../../application/postes";
import { Badge, Dl, Drawer, Empty, Legend, PageHead, ProMap, type MapPoint, type MapZone } from "../ui";
import { MAP_COLORS } from "../../couleurs";

// Rayon d'une commune autour de son centre ; une wilaya sans communes saisies (limitrophes) est un grand cercle.
const RAYON_COMMUNE = 4500;
const RAYON_WILAYA = 30000;

/** Zones d'un territoire touché, à leur vraie place : une commune, ou chacune des communes d'une wilaya. */
function zonesDe(
  territoire: TerritoireRef,
  centre: Coords | null,
  communes: Territoire[],
  color: string,
  label: string,
  id: string,
): MapZone[] {
  if (territoire.niveau === "commune") return centre ? [{ id, pos: centre, radius: RAYON_COMMUNE, color, label }] : [];
  if (territoire.niveau === "wilaya") {
    const siennes = communes.filter((c) => c.parent_id === territoire.id && c.latitude !== null && c.longitude !== null);
    if (siennes.length) {
      return siennes.map((c) => ({
        id: `${id}-${c.id}`,
        pos: [c.latitude as number, c.longitude as number] as Coords,
        radius: RAYON_COMMUNE,
        color,
        label: `${label} — ${c.nom}`,
      }));
    }
    return centre ? [{ id, pos: centre, radius: RAYON_WILAYA, color, label }] : [];
  }
  return []; // Plan national : tout le pays, pas de zone à dessiner.
}

export default function SituationPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const plans = usePlansActifs();
  const alertes = useAlertesTerritoires();
  const interventions = useInterventions(true);
  const communes = useTerritoires("commune").data ?? [];
  const planId = Number(params.get("plan")) || null;
  const onglet = ongletSuivi(params.get("onglet"));
  // Zones à risque en fond de carte, à la demande (la carte reste lisible par défaut).
  const [risques, setRisques] = useState(false);
  const zonesRisque = useZonesRisque();
  const interdites = useZonesInterdites();
  // Les modules et les autorités lisent la surveillance de la zone ; les autres comptes, la liste des zones à risque.
  const litSurveillance =
    !!user && (isAutorite(user) || ["agent_module", "responsable_module", "directeur_module"].includes(user.role_code));
  // Zones interdites dont le compte lit la surveillance (le serveur les choisit) : seules celles-là ouvrent leur page ;
  // les autres gardent leur infobulle publique, sans lien vers une page refusée.
  const lisibles = useZonesSurveillance("interdite", litSurveillance);
  const { t, tc, lang } = useI18n();
  // L4 : tentes du PCO et postes fixes des plans que le compte lit (le serveur choisit ; rien pour les autres).
  const lecteurPostes = !!user && (isAutorite(user) || conduitCrise(user) || ["responsable_module", "directeur_module"].includes(user.role_code));
  const postes = usePostesCarte(lecteurPostes);
  // D44 : pendant un plan actif, la carte se rafraîchit toutes les 15 s (plans, alertes et interventions).
  useRafraichissement((plans.data?.length ?? 0) > 0, () => {
    plans.reload();
    alertes.reload();
    interventions.reload();
    postes.reload();
  });
  if (!user) return null;
  const { bandeaux, communes: communesEnAlerte } = partagerAlertes(alertes.data ?? []);

  // L2 : le représentant en cours de l'autorité ouvre aussi la console du plan.
  const openPlan = (p: Plan) => (conduitCrise(user) ? navigate(`/pro/plans?id=${p.id}`) : setParams({ plan: String(p.id) }));
  const centre = (lat: number | null, lng: number | null): Coords | null => (lat !== null && lng !== null ? [lat, lng] : null);
  const fond: MapZone[] = risques
    ? (zonesRisque.data ?? [])
        .filter((z) => z.latitude !== null && z.longitude !== null && z.rayon_m)
        .map((z) => ({
          id: `risque-${z.id}`,
          pos: [z.latitude as number, z.longitude as number] as Coords,
          radius: z.rayon_m as number,
          color: COULEUR_RISQUE[z.type_code] ?? MAP_COLORS.neutral,
          label: z.libelle,
          sub: `${t(`zr.type.${z.type_code}`)} · ${t(`zr.niveau.${z.niveau}`)}`,
          solid: true,
          onClick: () => navigate("/pro/zones-risque"),
        }))
    : [];
  const ouvrables = new Set((lisibles.data ?? []).map((z) => z.zone_id));
  const couches = couchesInterdites(
    interdites.data ?? [],
    t,
    (z) => navigate(litSurveillance ? `/pro/zones-surveillees?zone=${z.id}` : "/pro/zones-risque"),
    (z) => !litSurveillance || ouvrables.has(z.id),
  );
  const zones: MapZone[] = [
    ...fond,
    ...communesEnAlerte.flatMap((a) =>
      zonesDe(
        a.territoire,
        centre(a.latitude, a.longitude),
        communes,
        MAP_COLORS.warning,
        t("sit.enAlerte", { territoire: a.territoire.nom, plans: a.raisons.map((r) => libellePlan(t, lang, r.plan_source)).join(", ") }),
        `alerte-${a.territoire.id}`,
      ),
    ),
    ...(plans.data ?? []).flatMap((p) =>
      zonesDe(
        p.territoire,
        centre(p.latitude, p.longitude),
        communes,
        MAP_COLORS.danger,
        t("sit.planPhase", { plan: libellePlan(t, lang, p), type: nomType(t, lang, p.type.code, p.type.libelle), phase: t(`dom.phase.${p.phase}`) }),
        `plan-${p.id}`,
      ),
    ),
    // Par-dessus les territoires en alerte et les plans : une zone interdite reste visible.
    ...couches.zones,
  ];
  const points: MapPoint[] = [
    ...(interventions.data ?? [])
      .filter((i) => i.signalement.latitude !== null && i.signalement.longitude !== null)
      .map(
        (i): MapPoint => ({
          id: `int-${i.id}`,
          pos: [i.signalement.latitude as number, i.signalement.longitude as number],
          color: i.etat === "hors_controle" ? MAP_COLORS.danger : MAP_COLORS.info,
          label: t("sit.interventionModule", { ref: i.reference, n: i.module.numero }),
          sub: `${tc(i.signalement.categorie_libelle)} — ${i.signalement.commune}`,
          onClick: () => navigate(`/pro/interventions?id=${i.id}`),
        }),
      ),
    ...couches.points,
    ...pointsPostes(postes.data ?? [], t, tc, (id) => {
      const plan = plans.data?.find((p) => p.id === id);
      if (plan) openPlan(plan);
    }),
  ];
  const first = zones[fond.length]?.pos ?? points[0]?.pos ?? zones[0]?.pos;
  const national = plans.data?.find((p) => p.niveau === "national");
  const rien = plans.data?.length === 0 && alertes.data?.length === 0;

  return (
    <div className="rc-page">
      <PageHead
        eyebrow={user.territoire_nom ?? undefined}
        title={t("sit.titre")}
        lead={t("sit.lead")}
        leadPlus={t("sit.leadPlus")}
      />

      {national && (
        <p className="pro-banner tone-danger">
          <strong>{t("sit.national")}</strong>{" "}
          <span>{nomType(t, lang, national.type.code, national.type.libelle)} — {t(`dom.phaseNom.${national.phase}`)}</span>
        </p>
      )}

      {/* L3 : territoires mis en alerte par leur autorité, sans plan déclenché. */}
      <BandeauxAlertesAutorite />

      {bandeaux.map((a) => (
        <p key={`bandeau-${a.territoire.id}`} className="pro-banner tone-warning" role="status">
          <strong>
            {t(a.territoire.niveau === "wilaya" ? "alerteNiveau.wilaya" : "alerteNiveau.autre", { nom: tc(a.territoire.nom) })}
          </strong>{" "}
          <span>
            {t("alerteNiveau.source", { plans: a.raisons.map((r) => libellePlan(t, lang, r.plan_source)).join(", ") })}{" "}
            {t("alerteNiveau.carte")}
          </span>
        </p>
      ))}

      <div className="map-legend-row">
        <Legend
          items={[
            { color: MAP_COLORS.danger, label: t("sit.planActif") },
            { color: MAP_COLORS.warning, label: t("alerteNiveau.legende") },
            { color: MAP_COLORS.info, label: t("sit.interventionEnCours") },
            ...((interdites.data ?? []).length > 0 ? [legendeInterdite(t)] : []),
            ...((postes.data ?? []).length > 0 ? legendePostes(t, (postes.data ?? []).some((c) => c.exercice)) : []),
          ]}
        />
        {(zonesRisque.data ?? []).length > 0 && (
          <label className="zr-retired-toggle">
            <input type="checkbox" checked={risques} onChange={(e) => setRisques(e.target.checked)} /> {t("zr.onMap")}
          </label>
        )}
      </div>
      <ProMap points={points} zones={zones} height={420} center={first} zoom={first ? 10 : 9} fit />

      {rien && (
        <section className="op-section">
          <Empty>{t("sit.rien")}</Empty>
        </section>
      )}

      {!rien && (
        <section className="op-section">
          <h2 className="op-h2">{t("tsit.plansActifs")}</h2>
          {plans.data?.length === 0 && <Empty>{t("tsit.aucunPlan")}</Empty>}
          <ul className="op-list">
            {plans.data?.map((p) => (
              <li key={p.id}>
                <button type="button" className="op-row grav-4" onClick={() => openPlan(p)}>
                  <span className="op-row__main">
                    <span className="op-row__ref">
                      {p.reference}
                      {p.exercice && t("tsit.exercice")}
                    </span>
                    <strong>{libellePlan(t, lang, p)}</strong>
                    <span className="op-row__desc">{nomType(t, lang, p.type.code, p.type.libelle)}</span>
                  </span>
                  <span className="op-row__side">
                    <Badge tone="danger">{t(`dom.phase.${p.phase}`)}</Badge>
                    {p.gravite === "critique" && <Badge tone="danger">{t("grav.critique")}</Badge>}
                    {p.exercice && <Badge tone="neutral">{t("pc.exercice")}</Badge>}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* Seules les communes : l'alerte de la wilaya est déjà dans le bandeau ci-dessus. */}
      {communesEnAlerte.length > 0 && (
        <section className="op-section">
          <details className="pro-plus">
            <summary>{t("alerteNiveau.communes", { n: communesEnAlerte.length })}</summary>
            <ul className="pro-list">
              {communesEnAlerte.map((a) => (
                <li key={a.territoire.id}>
                  <strong>{tc(a.territoire.nom)}</strong> —{" "}
                  {a.raisons.map((r) => t("alerteNiveau.voisin", { nom: tc(r.plan_source.territoire.nom) })).join(", ")}
                </li>
              ))}
            </ul>
          </details>
        </section>
      )}

      {planId && can(user, "effectifs:lire") && <PlanReadDrawer id={planId} onglet={onglet} onClose={() => setParams({})} />}
    </div>
  );
}

/** Lecture d'un plan et de ses effectifs (responsable, directeur de module). */
function PlanReadDrawer({ id, onglet, onClose }: { id: number; onglet: OngletSuivi | null; onClose: () => void }) {
  const { lang, t } = useI18n();
  const plan = usePlan(id);
  const effectifs = useEffectifs(id);
  useRafraichissement(plan.data?.etat === "declenche", () => {
    plan.reload();
    effectifs.reload();
  });
  const p = plan.data;
  return (
    <Drawer title={p ? libellePlan(t, lang, p) : t("pc.plan")} onClose={onClose}>
      {plan.error && <p className="pro-banner tone-danger is-compact">{plan.error}</p>}
      {p && (
        <div className="op-drawer">
          <Dl items={[[t("sit.phase"), t(`dom.phase.${p.phase}`)]]} />
          <SuiviPlan key={`${p.id}-${onglet ?? ""}`} plan={p} initial={onglet} />
          {/* L4 : tente du PCO (installer, rejoindre, déplacer) et poste fixe du PCF. */}
          <PostesCommandement plan={p} />
          <SuiviEnDirect plan={p} />
          {/* L4 (tâche C) : registre des réquisitions de l'autorité, lu par le PCF (rien pour un PCO : 403). */}
          <RegistreRequisitions plan={p} />
          {/* L1 : ouvert d'office pour le PCF dont le module attend d'être engagé. */}
          <details className="pro-plus" open={p.modules.some((m) => m.pilotable && !m.libere_le && m.etat === "attente")}>
            <summary>
              {t("sp.mod.list", { n: p.modules.filter((m) => !m.libere_le).length })} ·{" "}
              {t("sp.mod.engagedCount", { n: p.modules.filter((m) => !m.libere_le && m.etat !== "attente").length })}
            </summary>
            <ModulesMobilises plan={p} />
          </details>
          <details className="pro-plus">
            <summary>{t("sit.effectifs")}</summary>
            {effectifs.error && <p className="pro-sub">{effectifs.error}</p>}
            {effectifs.data && <EffectifsTable effectifs={effectifs.data} />}
          </details>
          <details className="pro-plus">
            <summary>{t("pc.plusDetails")}</summary>
            <Dl
              items={[
                [t("sit.niveau"), t("dem.titrePlan", { niveau: t(`dom.niveau.${p.niveau}`), territoire: p.territoire.nom })],
                [t("pc.type"), nomType(t, lang, p.type.code, p.type.libelle)],
                [t("pc.declencheCol"), t("pc.datePar", { date: formatDateTime(p.declenche_le, lang), par: p.declenche_par })],
                [t("pc.motif"), <TexteTraduisible key="motif" as="div" texte={p.motif} />],
                [t("sit.modulesMobilises"), String(p.modules.filter((m) => !m.libere_le).length)],
                ...(p.plan_englobant ? ([[t("sit.sousLe"), libellePlan(t, lang, p.plan_englobant)]] as [string, string][]) : []),
              ]}
            />
          </details>
        </div>
      )}
    </Drawer>
  );
}
