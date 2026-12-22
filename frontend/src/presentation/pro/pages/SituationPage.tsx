// Carte de situation (autorités ; rôles de module en lecture) : plans actifs en rouge, communes en alerte en orange,
// interventions en points. L'alerte d'une wilaya (niveau supérieur d'une commune sinistrée) est un bandeau : la
// colorier peindrait toutes ses communes, comme si elles étaient toutes en alerte. Le maire voit sa commune, le
// wali sa wilaya, le ministre tout.
// OC-12 C4 (D30) : les zones interdites d'accès sont toujours sur la carte, en violet (légende).
// OC-13 : un plan ouvert (?plan=) montre aux rôles de module son suivi en onglets (bilan pour le PCF, points de
// situation, main courante) et ses modules ; un lien de notification choisit l'onglet (?onglet=).

import { useState } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router";
import { useZonesRisque } from "../../../application/sprint3";
import { useZonesSurveillance } from "../../../application/surveillance";
import { COULEUR_RISQUE } from "../../../domain/risques";
import { useAuth } from "../../../application/auth/useAuth";
import { useAlertesTerritoires, useEffectifs, useInterventions, usePlan, usePlansActifsSi, useTerritoires } from "../../../application/orsec";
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
import { SuiviReleveMesures } from "../releve";
import { PostesCommandement } from "../postesCommandement";
import { SuiviEnDirect } from "../suiviGps";
import { RegistreRequisitions } from "../requisitions";
import { legendePostes, pointsPostes } from "../postesCarte";
import { usePostesCarte } from "../../../application/postes";
import { cheminEspace, plansDeLEspace, relevDuPlan } from "../espacePlan";
import { useLienPro } from "../espacePlanEtat";
import { useNomModule } from "../../../application/nomModule";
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
  extra: Pick<MapZone, "fiche" | "onClick"> = {},
): MapZone[] {
  if (territoire.niveau === "commune") return centre ? [{ id, pos: centre, radius: RAYON_COMMUNE, color, label, ...extra }] : [];
  if (territoire.niveau === "wilaya") {
    const siennes = communes.filter((c) => c.parent_id === territoire.id && c.latitude !== null && c.longitude !== null);
    if (siennes.length) {
      return siennes.map((c) => ({
        id: `${id}-${c.id}`,
        pos: [c.latitude as number, c.longitude as number] as Coords,
        radius: RAYON_COMMUNE,
        color,
        label: `${label} — ${c.nom}`,
        ...extra,
      }));
    }
    return centre ? [{ id, pos: centre, radius: RAYON_WILAYA, color, label, ...extra }] : [];
  }
  return []; // Plan national : tout le pays, pas de zone à dessiner.
}

/** `plan` : carte d'un seul plan (espace du plan, 17/12) : ni titre, ni liste des plans ; sa zone, les territoires mis
 *  en alerte à cause de lui, les interventions qui en relèvent et ses postes de commandement. Le plan est celui de
 *  l'espace (déjà relu) : la liste des plans actifs n'est pas relue ici. Les clics restent dans l'espace. */
export default function SituationPage({ plan: planFixe }: { plan?: Plan } = {}) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const tousLesPlans = usePlansActifsSi(!planFixe);
  const plans = planFixe ? { ...tousLesPlans, data: [planFixe], error: null, reload: () => undefined } : tousLesPlans;
  const toutesAlertes = useAlertesTerritoires();
  const alertes = planFixe
    ? { ...toutesAlertes, data: toutesAlertes.data?.filter((a) => a.raisons.some((r) => r.plan_source.id === planFixe.id)) }
    : toutesAlertes;
  const toutesInterventions = useInterventions(true);
  const interventions = planFixe
    ? { ...toutesInterventions, data: toutesInterventions.data?.filter((i) => relevDuPlan(planFixe, i.signalement)) }
    : toutesInterventions;
  // Dans l'espace du plan, un clic ouvre la vue de l'espace (sans en sortir) ; sans vue, pas de lien.
  const lien = useLienPro();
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
  const nomModule = useNomModule();
  // L4 : tentes du PCO et postes fixes des plans que le compte lit (le serveur choisit ; rien pour les autres).
  const lecteurPostes = !!user && (isAutorite(user) || conduitCrise(user) || ["responsable_module", "directeur_module"].includes(user.role_code));
  const tousLesPostes = usePostesCarte(lecteurPostes);
  const postes = planFixe ? { ...tousLesPostes, data: tousLesPostes.data?.filter((c) => c.plan_id === planFixe.id) } : tousLesPostes;
  // D44 : pendant un plan actif, la carte se rafraîchit toutes les 15 s (plans, alertes et interventions).
  useRafraichissement((plans.data?.length ?? 0) > 0, () => {
    plans.reload();
    alertes.reload();
    interventions.reload();
    postes.reload();
  });
  if (!user) return null;
  // Ancienne adresse d'un plan : attendre la liste avant de dessiner la carte (elle serait aussitôt quittée).
  if (!planFixe && planId && plans.data === undefined && !plans.error) return null;
  // 17/12 : l'ancienne adresse d'un plan (?plan=…&onglet=…, liens des notifications) mène dans l'espace du plan quand
  // il en ouvre un au compte ; sinon, sa lecture dans le tiroir, comme avant.
  const planEspace = !planFixe && planId ? plansDeLEspace(user, plans.data?.filter((p) => p.id === planId))[0] : undefined;
  if (planEspace) return <Navigate to={`${cheminEspace(planEspace.id)}${onglet ? `?onglet=${onglet}` : ""}`} replace />;
  const { bandeaux, communes: communesEnAlerte } = partagerAlertes(alertes.data ?? []);

  // 17/12 : un plan qui ouvre un espace au compte (autorité ou son représentant, PCF ou PCO d'un module mobilisé) s'ouvre
  // dans l'espace du plan ; sinon, sa lecture dans le tiroir.
  const openPlan = (p: Plan) =>
    plansDeLEspace(user, [p]).length > 0 ? navigate(cheminEspace(p.id)) : setParams({ plan: String(p.id) });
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
          onClick: lien("zones-risque") ? () => navigate(lien("zones-risque")!) : undefined,
        }))
    : [];
  const ouvrables = new Set((lisibles.data ?? []).map((z) => z.zone_id));
  const lienZone = (id: number) => (litSurveillance ? lien("zones-surveillees", `?zone=${id}`) : lien("zones-risque"));
  const couches = couchesInterdites(
    interdites.data ?? [],
    t,
    (z) => {
      const cible = lienZone(z.id);
      if (cible) navigate(cible);
    },
    (z) => (!litSurveillance || ouvrables.has(z.id)) && lienZone(z.id) !== null,
  );
  const zones: MapZone[] = [
    ...fond,
    ...communesEnAlerte.flatMap((a) =>
      zonesDe(
        a.territoire,
        centre(a.latitude, a.longitude),
        communes,
        MAP_COLORS.warning,
        tc(a.territoire.nom),
        `alerte-${a.territoire.id}`,
        {
          fiche: {
            etat: { texte: t("sit.fiche.enAlerte"), tone: "warning" },
            faits: [t("sit.fiche.aCauseDe", { plans: a.raisons.map((r) => libellePlan(t, lang, r.plan_source)).join(", ") })],
          },
        },
      ),
    ),
    ...(plans.data ?? []).flatMap((p) =>
      zonesDe(
        p.territoire,
        centre(p.latitude, p.longitude),
        communes,
        MAP_COLORS.danger,
        libellePlan(t, lang, p),
        `plan-${p.id}`,
        {
          fiche: {
            etat: { texte: t(`dom.phase.${p.phase}`), tone: "danger" },
            faits: [
              nomType(t, lang, p.type.code, p.type.libelle),
              ...(p.gravite === "critique" ? [t("grav.critique")] : []),
              ...(p.exercice ? [t("pc.exercice")] : []),
            ],
            action: t("sit.fiche.voirPlan"),
          },
          // Dans l'espace du plan, on y est déjà.
          onClick: planFixe ? undefined : () => openPlan(p),
        },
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
          // Suite 10, tâche 72 (revue IHM) : titre en clair (ce qui arrive, où), état en texte et en couleur, le module
          // par son nom ; la référence reste dans la page de l'intervention.
          label: `${tc(i.signalement.categorie_libelle)} — ${tc(i.signalement.commune)}`,
          sub: t("sit.interventionModule", { ref: i.reference, n: i.module.numero }),
          fiche: {
            etat: { texte: t(`dom.etatIntervention.${i.etat}`), tone: i.etat === "hors_controle" ? "danger" : "info" },
            faits: [nomModule(i.module.numero, i.module.nom)],
            action: t("sit.fiche.voirIntervention"),
          },
          onClick: lien("interventions", `?id=${i.id}`) ? () => navigate(lien("interventions", `?id=${i.id}`)!) : undefined,
        }),
      ),
    ...couches.points,
    ...pointsPostes(postes.data ?? [], t, tc, (id) => {
      const plan = plans.data?.find((p) => p.id === id);
      // Dans l'espace du plan, on y est déjà.
      if (plan && !planFixe) openPlan(plan);
    }),
  ];
  const first = zones[fond.length]?.pos ?? points[0]?.pos ?? zones[0]?.pos;
  const national = plans.data?.find((p) => p.niveau === "national");
  const rien = plans.data?.length === 0 && alertes.data?.length === 0;

  return (
    <div className="rc-page">
      {!planFixe && (
        <PageHead
          eyebrow={user.territoire_nom ?? undefined}
          title={t("sit.titre")}
          lead={t("sit.lead")}
          leadPlus={t("sit.leadPlus")}
        />
      )}

      {!planFixe && national && (
        <p className="pro-banner tone-danger">
          <strong>{t("sit.national")}</strong>{" "}
          <span>{nomType(t, lang, national.type.code, national.type.libelle)} — {t(`dom.phaseNom.${national.phase}`)}</span>
        </p>
      )}

      {/* L3 : territoires mis en alerte par leur autorité, sans plan déclenché. */}
      {!planFixe && <BandeauxAlertesAutorite />}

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

      {/* Espace du plan : tente du PCO (installer, rejoindre, déplacer), poste fixe du PCF et suivi en direct (L4). */}
      {/* Suite 10, tâche 72 : une seule carte ouverte dans la vue (les postes sont sur celle du dessus ; le suivi en
          direct s'ouvre à la demande). */}
      {planFixe && <PostesCommandement plan={planFixe} sansCarte />}
      {planFixe && <SuiviEnDirect plan={planFixe} replie />}

      {!planFixe && rien && (
        <section className="op-section">
          <Empty>{t("sit.rien")}</Empty>
        </section>
      )}

      {!planFixe && !rien && (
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
      {!planFixe && communesEnAlerte.length > 0 && (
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

      {!planFixe && planId && can(user, "effectifs:lire") && <PlanReadDrawer id={planId} onglet={onglet} onClose={() => setParams({})} />}
    </div>
  );
}

/** Lecture d'un plan et de ses effectifs (responsable, directeur de module). */
function PlanReadDrawer({ id, onglet, onClose }: { id: number; onglet: OngletSuivi | null; onClose: () => void }) {
  const { lang, t } = useI18n();
  const { user } = useAuth();
  const plan = usePlan(id);
  useRafraichissement(plan.data?.etat === "declenche", plan.reload);
  const p = plan.data;
  // Module libéré au relèvement mais qui suit encore sa mesure (santé, solidarité) : son PCO n'a plus l'espace du plan,
  // il la remplit ici ; son PCF l'a aussi dans ses comptes rendus.
  const mesures =
    !!p && !!user && p.etat === "declenche" && p.phase === "rehabilitation" && user.module_numero !== null
    && ["directeur_module", "responsable_module"].includes(user.role_code)
    && p.modules.some((m) => m.numero === user.module_numero);
  return (
    <Drawer title={p ? libellePlan(t, lang, p) : t("pc.plan")} onClose={onClose}>
      {plan.error && <p className="pro-banner tone-danger is-compact">{plan.error}</p>}
      {p && mesures && <SuiviReleveMesures planId={p.id} module={user.module_numero ?? undefined} enHaut />}
      {p && <LecturePlan plan={p} onglet={onglet} />}
    </Drawer>
  );
}

/** Lecture d'un plan : suivi (si `avecSuivi`), postes de commandement, suivi en direct, réquisitions, modules mobilisés
 *  (le PCF y engage son module) et effectifs. Tiroir de la situation, et vue « Modules et postes » de l'espace du plan
 *  du PCF (17/12), où le suivi est rangé dans d'autres onglets. */
export function LecturePlan({
  plan: p,
  onglet = null,
  avecSuivi = true,
  avecCarte = true,
}: {
  plan: Plan;
  onglet?: OngletSuivi | null;
  avecSuivi?: boolean;
  /** Postes de commandement et suivi en direct (dans l'espace du plan : vue « Carte »). */
  avecCarte?: boolean;
}) {
  const { lang, t } = useI18n();
  const effectifs = useEffectifs(p.id);
  useRafraichissement(p.etat === "declenche", effectifs.reload);
  return (
    <div className="op-drawer">
      <Dl items={[[t("sit.phase"), t(`dom.phase.${p.phase}`)]]} />
      {avecSuivi && <SuiviPlan key={`${p.id}-${onglet ?? ""}`} plan={p} initial={onglet} />}
      {/* L4 : tente du PCO (installer, rejoindre, déplacer) et poste fixe du PCF. */}
      {avecCarte && <PostesCommandement plan={p} />}
      {avecCarte && <SuiviEnDirect plan={p} />}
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
  );
}
