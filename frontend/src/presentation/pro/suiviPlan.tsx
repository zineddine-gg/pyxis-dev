// Suivi d'un plan déclenché (OC-13), en onglets pour garder la console lisible :
// - Bilan (autorité, PCF) : dernier point de la Protection civile, dernier point de chaque module, retard en minutes ;
// - Points de situation : formulaire du PCO d'un module mobilisé (chiffres, aucun nom de personne ; moyens engagés
//   choisis dans l'inventaire du module avec leur quantité ; besoins choisis parmi les missions prédéfinies des autres
//   modules, comme une demande de renfort ; précisions dictées) et liste des points (le PCO ne lit que son module) ;
// - Main courante : chronologie horodatée du plan, du plus récent au plus ancien, filtrable par catégorie.
// S'y ajoute la liste des modules mobilisés : en attente ou engagés sur le terrain (L1), le PCF d'un module l'engage
// ou le remet en attente ; un ancien module ajouté par l'autorité (D42, retiré) reste marqué « supplémentaire ».
// Le serveur reste juge : un refus s'affiche tel qu'il le renvoie.
// OC-13 C7 (D43) : onglets « Comptes rendus en retard » (autorité, PCF) et « Agents sans réponse » (PCO, PCF), voir
// rappelsPlan.tsx.
// OC-12 C2 (D28) : onglet « Évacuations » (evacuations.tsx).
// OC-13 C5 (D41) : onglet « Niveau supérieur » (autorité du plan et autorité destinataire), voir pointsSuperieurs.tsx.

import { useState, type FormEvent } from "react";
import { useAuth } from "../../application/auth/useAuth";
import { useI18n } from "../../application/i18n";
import { useReferentiel } from "../../application/orsec";
import { suiviPlanActions, useBilan, useMainCourante, useOptionsPoint, usePointsSituation } from "../../application/suiviPlan";
import { errorMessage } from "../../application/useAsync";
import type { Plan } from "../../domain/orsec";
import { voitLesOutils } from "../../domain/outilsMetier";
import { voitNiveauSuperieur } from "../../domain/pointsSuperieurs";
import { litLesRetards, voitLesAgentsSansReponse } from "../../domain/rappels";
import {
  CATEGORIES_MAIN_COURANTE,
  CHIFFRE_MAX,
  CHIFFRES,
  MAIN_COURANTE_PAGE,
  MOTIFS_ATTENTE,
  MOTIFS_ENGAGEMENT,
  MOYENS_POINT_MAX,
  PRECISION_AUTRE_MIN,
  PRECISION_BESOIN_MIN,
  PRECISION_MOTIF_MAX,
  PRECISION_POINT_MAX,
  besoinComplet,
  chiffreValide,
  enAttente,
  erreurMotif,
  litLeBilan,
  peutEnvoyerPoint,
  precisionDuMotif,
  quantiteValide,
  type BesoinModuleIn,
  type CategorieMainCourante,
  type Chiffre,
  type ModuleBesoinOption,
  type MotifAttente,
  type MotifEngagement,
  type MoyenEngageIn,
  type MoyenRecense,
  type OngletSuivi,
  type PointSituation,
  ONGLETS_SUIVI as ONGLETS,
} from "../../domain/suiviPlan";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { FilMessagesPcf, RegistreDecisionsPcf } from "./demandesPcf";
import { DemandesPcPanneau, PreparationModules } from "./demandesPc";
import { EvacuationsPlanVue } from "./evacuations";
import { OutilsMetier } from "./outilsMetier";
import { PointsSuperieursPlanVue } from "./pointsSuperieurs";
import { AgentsSansReponseVue, ComptesRendusRetardVue } from "./rappelsPlan";
import { btn, useSpace } from "./space";
import { useToast } from "./useToast";
import { Badge, Chips, Drawer, Empty, Field, Kpi, KpiRow } from "./ui";
import "./renforts.css";
import "./suivi.css";

/** Erreur de chargement : message du serveur (refus compris) et bouton pour recharger. */
export function ErreurChargement({ message, onReload }: { message: string; onReload: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  return (
    <div className="pro-banner tone-danger is-compact suivi-erreur" role="alert">
      <span>{message}</span>
      <button type="button" className={btn(space, "soft", true)} onClick={onReload}>{t("sp.reload")}</button>
    </div>
  );
}

/** Onglets du suivi d'un plan. `initial` : onglet demandé (lien d'une notification). `seulement` : espace du plan
 *  (17/12), où chaque onglet du suivi est une vue à part : on n'affiche que ceux-là, sans titre ni puces s'il n'y en a
 *  qu'un. */
export function SuiviPlan({ plan, initial, seulement }: { plan: Plan; initial?: OngletSuivi | null; seulement?: OngletSuivi[] }) {
  const { t } = useI18n();
  const { user } = useAuth();
  const bilan = !!user && litLeBilan(user);
  const retards = !!user && litLesRetards(user);
  const agents = !!user && voitLesAgentsSansReponse(user);
  const superieur = !!user && voitNiveauSuperieur(user, plan);
  const outils = !!user && voitLesOutils(user);
  const disponibles = ONGLETS.filter(
    (o) =>
      (!seulement || seulement.includes(o)) &&
      (o !== "bilan" || bilan) &&
      (o !== "retards" || retards) &&
      (o !== "agents" || agents) &&
      (o !== "superieur" || superieur) &&
      (o !== "outils" || outils) &&
      // L4 : fil des PCF du plan, seulement si le serveur dit que ce compte le lit (PCF compétents, autorité).
      (o !== "messages-pcf" || !!plan.peut_lire_messages_pcf) &&
      (o !== "decisions-pcf" || !!plan.peut_lire_decisions_pcf) &&
      (o !== "preparation" || !!plan.peut_lire_preparation) &&
      (o !== "demandes-pc" || !!plan.peut_lire_demandes_pc),
  );
  const [onglet, setOnglet] = useState<OngletSuivi>(
    initial && disponibles.includes(initial) ? initial : disponibles[0],
  );
  if (!user || !onglet) return null;
  const seul = !!seulement && disponibles.length === 1;

  return (
    <section className="suivi-plan" aria-label={seul ? t(`sp.tab.${onglet}`) : t("sp.title")}>
      {!seul && <h3 className="op-h3">{t("sp.title")}</h3>}
      {!seul && (
        <Chips<OngletSuivi>
          label={t("sp.title")}
          value={onglet}
          onChange={setOnglet}
          options={disponibles.map((o) => ({ value: o, label: t(`sp.tab.${o}`) }))}
        />
      )}
      <div className="suivi-plan__panneau">
        {onglet === "bilan" && <BilanVue plan={plan} />}
        {onglet === "points" && <PointsVue plan={plan} />}
        {/* OC-12 C2 (D28) : évacuations proposées, décidées et transmises aux modules. */}
        {onglet === "evacuations" && <EvacuationsPlanVue plan={plan} />}
        {onglet === "main-courante" && <MainCouranteVue plan={plan} />}
        {onglet === "messages-pcf" && <FilMessagesPcf plan={plan} />}
        {onglet === "decisions-pcf" && <RegistreDecisionsPcf plan={plan} />}
        {onglet === "preparation" && <PreparationModules plan={plan} />}
        {onglet === "demandes-pc" && <DemandesPcPanneau plan={plan} />}
        {onglet === "retards" && <ComptesRendusRetardVue plan={plan} />}
        {onglet === "agents" && <AgentsSansReponseVue plan={plan} />}
        {onglet === "superieur" && <PointsSuperieursPlanVue plan={plan} />}
        {onglet === "outils" && <OutilsMetier plan={plan} />}
      </div>
    </section>
  );
}

/* ---------------------------------------------------------------- bilan */

function BilanVue({ plan }: { plan: Plan }) {
  const { t, lang, tc } = useI18n();
  const bilan = useBilan(plan.id);
  const b = bilan.data;
  if (bilan.error) return <ErreurChargement message={bilan.error} onReload={bilan.reload} />;
  if (!b) return <p className="pro-sub">{t("s3.loading")}</p>;
  const pc = b.protection_civile;

  return (
    <>
      {b.retard_minutes === null ? (
        // L1 : en relèvement, chaque module mobilisé rend compte au délai du relèvement ; plan levé : plus rien.
        <p className="pro-sub">
          {plan.etat !== "declenche"
            ? t("grav.bilan.leve")
            : b.phase === "rehabilitation"
              ? t("grav.bilan.releve", { n: b.intervalle_minutes })
              : t("sp.bilan.noDelay")}
        </p>
      ) : b.retard_minutes > 0 ? (
        <p className="pro-banner tone-danger" role="alert">
          <strong>{t("sp.bilan.late", { n: b.retard_minutes })}</strong>{" "}
          <span>{t("grav.bilan.every", { n: b.intervalle_minutes, r: t(`grav.regime.${b.regime ?? "normale"}`) })}</span>
        </p>
      ) : (
        <p className="pro-banner tone-success is-compact" role="status">
          {t("sp.bilan.upToDate")} {t("grav.bilan.every", { n: b.intervalle_minutes, r: t(`grav.regime.${b.regime ?? "normale"}`) })}
        </p>
      )}

      <h4>{t("sp.bilan.pc")}</h4>
      {pc ? (
        <>
          <p className="pro-sub">
            {t("sp.point.by", { who: pc.auteur, date: formatDateTime(pc.cree_le, lang) })} · {pc.territoire.nom}
          </p>
          <KpiRow>
            {CHIFFRES.map((c) => (
              <Kpi key={c} label={t(`sp.chiffre.${c}`)} value={pc[c]} tone={c === "deces" && pc[c] > 0 ? "danger" : "neutral"} />
            ))}
          </KpiRow>
          <TextesPoint point={pc} />
        </>
      ) : (
        <Empty>{t("sp.bilan.pcNone")}</Empty>
      )}

      {b.hebergement && (
        // L6 (partie OC) : occupation tenue par le module 7 sur les sites ouverts pour ce plan.
        <>
          <h4>{t("sp.heb.title")}</h4>
          <p className="pro-sub">
            {t("sp.heb.lead")}
            {b.hebergement.maj_le && ` ${t("sp.heb.maj", { date: formatDateTime(b.hebergement.maj_le, lang) })}`}
          </p>
          <KpiRow>
            <Kpi label={t("sp.heb.sites")} value={b.hebergement.sites_ouverts} tone="neutral" />
            <Kpi label={t("sp.heb.occupation")} value={b.hebergement.occupation} tone="neutral" />
            <Kpi label={t("sp.heb.capacite")} value={b.hebergement.capacite} tone="neutral" />
          </KpiRow>
        </>
      )}

      <h4>{t("sp.bilan.modules")}</h4>
      <p className="pro-sub">{t("sp.bilan.noSum")}</p>
      {b.derniers_points.length === 0 ? (
        <Empty>{t("sp.points.empty")}</Empty>
      ) : (
        <div className="rc-table-wrap">
          <table className="rc-table">
            <caption className="suivi-sr">{t("sp.bilan.modules")}</caption>
            <thead>
              <tr>
                <th scope="col">{t("sp.module")}</th>
                <th scope="col">{t("sp.date")}</th>
                {CHIFFRES.map((c) => (
                  <th key={c} scope="col">{t(`sp.chiffre.${c}`)}</th>
                ))}
                <th scope="col">{t("sp.needs")}</th>
              </tr>
            </thead>
            <tbody>
              {b.derniers_points.map((p) => (
                <tr key={p.id}>
                  <td>
                    <strong>{p.module_numero}.</strong> {tc(p.module_nom)}
                    <small className="pro-sub"> · {p.territoire.nom}</small>
                  </td>
                  <td>{formatDateTime(p.cree_le, lang)}</td>
                  {CHIFFRES.map((c) => (
                    <td key={c}>{p[c]}</td>
                  ))}
                  <td>
                    {p.besoins_modules.length > 0
                      ? p.besoins_modules.map((b) => (
                          <Badge key={b.module_numero} tone="warning">
                            {t("sp.needs.to", { n: b.module_numero })}
                          </Badge>
                        ))
                      : p.besoins
                        ? <Badge tone="warning">{t("sp.needs.yes")}</Badge>
                        : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <h4>{t("sp.bilan.needs")}</h4>
      {b.derniers_points.some(aDesBesoins) ? (
        <ul className="op-list">
          {b.derniers_points.filter(aDesBesoins).map((p) => (
            <li key={p.id}>
              <div className="op-row is-static">
                <span className="op-row__main">
                  <strong>
                    {t("sp.moduleN", { n: p.module_numero })} — {tc(p.module_nom)} · {tc(p.territoire.nom)}
                  </strong>
                  <TextesPoint point={p} />
                </span>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <Empty>{t("sp.bilan.needsNone")}</Empty>
      )}
    </>
  );
}

/** Moyens engagés et besoins d'un point : listes choisies par le PCO, précisions dictées, textes d'un point ancien. */
function TextesPoint({ point }: { point: PointSituation }) {
  const { t, tc } = useI18n();
  const moyens = point.moyens.map((m) => `${m.quantite} × ${m.libelle}`).join(", ");
  if (!moyens && !point.moyens_engages && point.besoins_modules.length === 0 && !point.besoins) return null;
  return (
    <dl className="rc-facts suivi-point">
      {(moyens || point.moyens_engages) && (
        <div>
          <dt>{t("sp.means")}</dt>
          <dd className="suivi-texte">
            {moyens}
            {moyens && point.moyens_engages && <br />}
            {point.moyens_engages && <em>{point.moyens_engages}</em>}
          </dd>
        </div>
      )}
      {point.besoins_modules.length > 0 && (
        <div>
          <dt>{t("sp.needs")}</dt>
          <dd>
            <ul className="suivi-besoins">
              {point.besoins_modules.map((b) => (
                <li key={b.module_numero}>
                  <strong>
                    {t("sp.moduleN", { n: b.module_numero })} — {tc(b.module_nom)}
                  </strong>
                  {b.missions.length > 0 && (
                    <ul>
                      {b.missions.map((m) => (
                        <li key={m.code}>{m.texte}</li>
                      ))}
                    </ul>
                  )}
                  {b.precision && <em className="suivi-texte">{b.precision}</em>}
                </li>
              ))}
            </ul>
          </dd>
        </div>
      )}
      {point.besoins && (
        <div>
          <dt>{t("sp.needs.old")}</dt>
          <dd className="suivi-texte">{point.besoins}</dd>
        </div>
      )}
    </dl>
  );
}

/** Le point a-t-il des besoins (structurés, ou texte d'un point ancien) ? */
const aDesBesoins = (p: PointSituation) => p.besoins_modules.length > 0 || !!p.besoins;

/* ---------------------------------------------------------------- points de situation */

function PointsVue({ plan }: { plan: Plan }) {
  const { t, lang, tc } = useI18n();
  const space = useSpace();
  const { user } = useAuth();
  const points = usePointsSituation(plan.id);
  const [formulaire, setFormulaire] = useState(false);
  const peutEnvoyer = !!user && peutEnvoyerPoint(user, plan);
  const liste = points.data ?? [];

  return (
    <>
      {peutEnvoyer && (
        <div className="s3-actions">
          <button type="button" className={btn(space, "primary")} onClick={() => setFormulaire(true)}>
            {t("sp.send")}
          </button>
        </div>
      )}
      {user?.role_code === "responsable_module" && !peutEnvoyer && plan.etat === "declenche" && (
        <p className="pro-sub">{t("sp.cannotSend")}</p>
      )}
      {user?.role_code === "responsable_module" && <p className="pro-sub">{t("sp.points.ownModule")}</p>}
      {points.error && <ErreurChargement message={points.error} onReload={points.reload} />}
      {!points.data && !points.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {points.data && liste.length === 0 && <Empty>{t("sp.points.empty")}</Empty>}
      {liste.length > 0 && (
        <ul className="op-list">
          {liste.map((p) => (
            <li key={p.id}>
              <div className="op-row is-static">
                <span className="op-row__main">
                  <span className="op-row__ref">{t("sp.point.by", { who: p.auteur, date: formatDateTime(p.cree_le, lang) })}</span>
                  <strong>
                    {t("sp.moduleN", { n: p.module_numero })} — {tc(p.module_nom)} · {tc(p.territoire.nom)}
                  </strong>
                  <span className="op-row__desc">
                    {CHIFFRES.map((c) => `${t(`sp.chiffre.${c}`)} : ${p[c]}`).join(" · ")}
                  </span>
                  <TextesPoint point={p} />
                </span>
                {aDesBesoins(p) && (
                  <span className="op-row__side">
                    <Badge tone="warning">{t("sp.needs.yes")}</Badge>
                  </span>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
      {formulaire && <PointDialog plan={plan} onClose={() => setFormulaire(false)} />}
    </>
  );
}

const VIDE: Record<Chiffre, string> = { deces: "", blesses: "", disparus: "", sinistres: "", heberges: "" };

/** Suite 11, tâche 89 (P2 de la revue IHM) : valeurs du dernier point du même module (et du même territoire), pour
 *  pré-remplir le formulaire. Les moyens qui ne sont plus recensés ou plus disponibles sont laissés de côté, la quantité
 *  est bornée à celle recensée ; les besoins visent seulement des modules encore proposés. */
function depuisDernierPoint(dernier: PointSituation, moyensRecenses: MoyenRecense[], modules: { numero: number }[]) {
  const chiffres = Object.fromEntries(CHIFFRES.map((c) => [c, String(dernier[c])])) as Record<Chiffre, string>;
  const moyens = new Map<number, string>();
  for (const m of dernier.moyens) {
    const recense = moyensRecenses.find((r) => r.id === m.moyen_id);
    if (recense && recense.etat !== "indisponible" && moyens.size < MOYENS_POINT_MAX)
      moyens.set(recense.id, String(Math.min(m.quantite, recense.quantite)));
  }
  const besoins: BesoinModuleIn[] = dernier.besoins_modules
    .filter((b) => modules.some((m) => m.numero === b.module_numero))
    .map((b) => ({ module_numero: b.module_numero, missions: b.missions.map((x) => x.code), precision: b.precision }));
  return { chiffres, moyens, precisionMoyens: dernier.moyens_engages, besoins };
}

/** Le PCO envoie un point de situation : cinq chiffres (≥ 0), moyens engagés choisis dans l'inventaire de son module
 *  (avec la quantité), besoins choisis parmi les missions prédéfinies des autres modules ; précisions dictées ; jamais
 *  de nom de personne. Suite 11, tâche 89 : pré-rempli avec le dernier point du même module (les chiffres restent
 *  modifiables), avec « Rien de changé, renvoyer » ; un point renvoyé est un nouveau point, daté de son envoi. */
function PointDialog({ plan, onClose }: { plan: Plan; onClose: () => void }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const { user } = useAuth();
  const options = useOptionsPoint(plan.id);
  const points = usePointsSituation(plan.id);
  const dernier =
    points.data?.find((p) => p.module_numero === user?.module_numero && p.territoire.id === user?.territoire_id) ??
    points.data?.find((p) => p.module_numero === user?.module_numero) ??
    null;
  const [prerempli, setPrerempli] = useState<ReturnType<typeof depuisDernierPoint> | null>(null);
  const [chiffres, setChiffres] = useState<Record<Chiffre, string>>(VIDE);
  // Moyen choisi → quantité saisie (texte, validé à l'envoi).
  const [moyens, setMoyens] = useState<Map<number, string>>(new Map());
  const [precisionMoyens, setPrecisionMoyens] = useState("");
  const [besoins, setBesoins] = useState<BesoinModuleIn[]>([]);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const o = options.data;
  // Pré-remplissage, une seule fois, quand le dernier point et les listes sont arrivés.
  if (o && dernier && prerempli === null) {
    const valeurs = depuisDernierPoint(dernier, o.moyens, o.modules);
    setPrerempli(valeurs);
    setChiffres(valeurs.chiffres);
    setMoyens(valeurs.moyens);
    setPrecisionMoyens(valeurs.precisionMoyens);
    setBesoins(valeurs.besoins);
  }
  const inchange =
    prerempli !== null &&
    JSON.stringify([chiffres, [...moyens], precisionMoyens, besoins]) ===
      JSON.stringify([prerempli.chiffres, [...prerempli.moyens], prerempli.precisionMoyens, prerempli.besoins]);

  function basculerMoyen(m: MoyenRecense) {
    setMoyens((avant) => {
      const apres = new Map(avant);
      if (apres.has(m.id)) apres.delete(m.id);
      else if (apres.size < MOYENS_POINT_MAX) apres.set(m.id, "1");
      return apres;
    });
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    const faux = CHIFFRES.find((c) => !chiffreValide(chiffres[c]));
    if (faux) {
      setErreur(t("sp.form.number", { champ: t(`sp.chiffre.${faux}`), max: CHIFFRE_MAX.toLocaleString() }));
      return;
    }
    const engages: MoyenEngageIn[] = [];
    for (const [id, quantite] of moyens) {
      const recense = o?.moyens.find((m) => m.id === id);
      const n = Number(quantite);
      if (!recense || !quantiteValide(n, recense.quantite)) {
        setErreur(t("sp.form.qty", { moyen: recense?.designation ?? "?", max: recense?.quantite ?? 1 }));
        return;
      }
      engages.push({ moyen_id: id, quantite: n });
    }
    if (precisionMoyens.trim().length > PRECISION_POINT_MAX) {
      setErreur(t("sp.form.tooLong"));
      return;
    }
    const incomplet = besoins.find((b) => !besoinComplet(b));
    if (incomplet) {
      setErreur(t("sp.needs.incomplete", { n: incomplet.module_numero, min: PRECISION_BESOIN_MIN, max: PRECISION_POINT_MAX }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await suiviPlanActions.envoyerPoint(plan.id, {
        deces: Number(chiffres.deces || 0),
        blesses: Number(chiffres.blesses || 0),
        disparus: Number(chiffres.disparus || 0),
        sinistres: Number(chiffres.sinistres || 0),
        heberges: Number(chiffres.heberges || 0),
        moyens: engages,
        precision_moyens: precisionMoyens.trim(),
        besoins_modules: besoins.map((b) => ({ ...b, precision: b.precision.trim() })),
      });
      notify(t("sp.sent"));
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t("sp.send")}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          {/* Suite 11, tâche 89 : renvoie le point tel qu'il a été pré-rempli (un nouveau point, daté de maintenant). */}
          {prerempli && (
            <button type="submit" form="point-situation-form" className={btn(space, "soft")} disabled={pending || !o || !inchange}>
              {t("s11.point.renvoyer")}
            </button>
          )}
          <button type="submit" form="point-situation-form" className={btn(space, "primary")} disabled={pending || !o}>
            {pending ? t("sp.sending") : t("sp.sendShort")}
          </button>
        </div>
      }
    >
      <form id="point-situation-form" className="pro-form" onSubmit={submit} noValidate>
        <p className="pro-callout is-wide">{t("sp.form.privacy")}</p>
        {prerempli && dernier && (
          <p className="pro-callout tone-info is-wide" role="status">
            {t("s11.point.prerempli", { date: formatDateTime(dernier.cree_le, lang) })}
          </p>
        )}
        {CHIFFRES.map((c) => (
          <Field key={c} label={t(`sp.chiffre.${c}`)}>
            <input
              className="pro-input"
              type="number"
              inputMode="numeric"
              min={0}
              max={CHIFFRE_MAX}
              step={1}
              placeholder="0"
              value={chiffres[c]}
              aria-invalid={!chiffreValide(chiffres[c])}
              onChange={(e) => setChiffres((v) => ({ ...v, [c]: e.target.value }))}
            />
            {c === "heberges" && o?.hebergement && (
              // L6 (partie OC) : occupation des sites ouverts tenue par le module 7, reprise sur demande du PCO.
              <p className="pro-sub">
                {t("sp.heb.form", { occ: o.hebergement.occupation, cap: o.hebergement.capacite, n: o.hebergement.sites_ouverts })}{" "}
                <button type="button" className={btn(space, "soft", true)}
                  onClick={() => setChiffres((v) => ({ ...v, heberges: String(o.hebergement?.occupation ?? 0) }))}>
                  {t("sp.heb.reprendre")}
                </button>
              </p>
            )}
          </Field>
        ))}

        {options.error && <div className="is-wide"><ErreurChargement message={options.error} onReload={options.reload} /></div>}
        {!o && !options.error && <p className="pro-sub is-wide">{t("s3.loading")}</p>}
        {o && (
          <>
            <ChoixMoyens
              moyens={o.moyens}
              choisis={moyens}
              onToggle={basculerMoyen}
              onQuantite={(id, q) => setMoyens((avant) => new Map(avant).set(id, q))}
            />
            <Field
              label={t(o.moyens.length ? "sp.means.precision" : "sp.means.precisionOnly")}
              hint={t("sp.form.max", { n: PRECISION_POINT_MAX })}
              wide
            >
              <TexteDictable rows={2} maxLength={PRECISION_POINT_MAX} value={precisionMoyens} onChange={setPrecisionMoyens} />
            </Field>
            <ChoixBesoins modules={o.modules} besoins={besoins} onChange={setBesoins} />
          </>
        )}
        {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      </form>
    </Drawer>
  );
}

/** Moyens recensés du module : on touche un moyen pour l'engager, puis on règle la quantité (au plus celle recensée).
 *  Un moyen indisponible ne s'engage pas. Sans moyen recensé, l'écran le dit (la précision dictée reste). */
function ChoixMoyens({
  moyens,
  choisis,
  onToggle,
  onQuantite,
}: {
  moyens: MoyenRecense[];
  choisis: Map<number, string>;
  onToggle: (m: MoyenRecense) => void;
  onQuantite: (id: number, quantite: string) => void;
}) {
  const { t } = useI18n();
  const space = useSpace();
  return (
    <div className={`${space}-field is-wide`} role="group" aria-labelledby="point-moyens-titre">
      <span id="point-moyens-titre" className={`${space}-field__label`}>{t("sp.means")}</span>
      {moyens.length === 0 ? (
        <p className="pro-banner tone-info is-compact">{t("sp.means.none")}</p>
      ) : (
        <>
          <span className={`${space}-field__hint`}>{t("sp.means.choose")}</span>
          <div className="renfort-suggestions">
            {moyens.map((m) => {
              const actif = choisis.has(m.id);
              const indisponible = m.etat === "indisponible";
              return (
                <button
                  key={m.id}
                  type="button"
                  className={actif ? "is-active" : ""}
                  aria-pressed={actif}
                  disabled={indisponible && !actif}
                  onClick={() => onToggle(m)}
                >
                  <span>{m.designation}</span>
                  <em>
                    {indisponible ? t("sp.means.unavailable") : m.etat === "engage" ? t("sp.means.engaged") : `× ${m.quantite}`}
                  </em>
                </button>
              );
            })}
          </div>
          {choisis.size > 0 && (
            <ul className="renfort-envoi suivi-quantites">
              {moyens
                .filter((m) => choisis.has(m.id))
                .map((m) => {
                  const valeur = choisis.get(m.id) ?? "1";
                  return (
                    <li key={m.id}>
                      <span className="suivi-quantites__nom">{m.designation}</span>
                      <input
                        className="pro-input"
                        type="number"
                        inputMode="numeric"
                        min={1}
                        max={m.quantite}
                        step={1}
                        aria-label={t("sp.means.qty", { moyen: m.designation })}
                        aria-invalid={!quantiteValide(Number(valeur), m.quantite)}
                        value={valeur}
                        onChange={(e) => onQuantite(m.id, e.target.value)}
                      />
                      <small className="pro-sub">{t("sp.means.of", { n: m.quantite })}</small>
                      <button type="button" className={btn(space, "soft", true)} onClick={() => onToggle(m)}>
                        {t("sp.needs.remove")}
                      </button>
                    </li>
                  );
                })}
            </ul>
          )}
        </>
      )}
    </div>
  );
}

/** Besoins : aide attendue d'autres modules, comme une demande de renfort. On choisit le module visé (mobilisés
 *  d'abord), puis ses missions prédéfinies ; la précision est dictée (obligatoire si aucune mission n'est choisie). */
function ChoixBesoins({
  modules,
  besoins,
  onChange,
}: {
  modules: ModuleBesoinOption[];
  besoins: BesoinModuleIn[];
  onChange: (b: BesoinModuleIn[]) => void;
}) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const nomModule = (m: ModuleBesoinOption) => (lang === "ar" && m.nom_arabe) || m.nom;
  const [choix, setChoix] = useState("");
  const libres = modules.filter((m) => !besoins.some((b) => b.module_numero === m.numero));
  const maj = (numero: number, f: (b: BesoinModuleIn) => BesoinModuleIn) =>
    onChange(besoins.map((b) => (b.module_numero === numero ? f(b) : b)));

  function ajouter() {
    const numero = Number(choix);
    if (!numero || besoins.some((b) => b.module_numero === numero)) return;
    onChange([...besoins, { module_numero: numero, missions: [], precision: "" }]);
    setChoix("");
  }

  return (
    <div className={`${space}-field is-wide`} role="group" aria-labelledby="point-besoins-titre">
      <span id="point-besoins-titre" className={`${space}-field__label`}>{t("sp.needs")}</span>
      <span className={`${space}-field__hint`}>{t("sp.needs.lead")}</span>
      {besoins.map((b) => {
        const module = modules.find((m) => m.numero === b.module_numero);
        if (!module) return null;
        const choisie = (code: string) => b.missions.includes(code);
        return (
          <section key={b.module_numero} className="renfort-module" aria-label={module.nom}>
            <h3>
              {module.numero}. {nomModule(module)}{" "}
              <Badge tone={module.mobilise ? "success" : "neutral"}>
                {t(module.mobilise ? "sp.needs.mobilised" : "sp.needs.notMobilised")}
              </Badge>
            </h3>
            {module.missions.length > 0 ? (
              <div className="renfort-suggestions">
                {module.missions.map((s) => (
                  <button
                    key={s.code}
                    type="button"
                    className={choisie(s.code) ? "is-active" : ""}
                    aria-pressed={choisie(s.code)}
                    title={s.reference}
                    onClick={() =>
                      maj(b.module_numero, (x) => ({
                        ...x,
                        missions: choisie(s.code) ? x.missions.filter((c) => c !== s.code) : [...x.missions, s.code],
                      }))
                    }
                  >
                    <span>{s.texte}</span>
                    <em>{s.origine === "dpc" ? t("sp.needs.dpc") : t("sp.needs.team")}</em>
                  </button>
                ))}
              </div>
            ) : (
              <p className="pro-sub">{t("sp.needs.noMission")}</p>
            )}
            <Field
              label={t(b.missions.length ? "sp.needs.precision" : "sp.needs.precisionRequired")}
              hint={t("sp.form.max", { n: PRECISION_POINT_MAX })}
              wide
            >
              <TexteDictable
                rows={2}
                maxLength={PRECISION_POINT_MAX}
                value={b.precision}
                onChange={(precision) => maj(b.module_numero, (x) => ({ ...x, precision }))}
              />
            </Field>
            <div>
              <button
                type="button"
                className={btn(space, "soft", true)}
                onClick={() => onChange(besoins.filter((x) => x.module_numero !== b.module_numero))}
              >
                {t("sp.needs.remove")}
              </button>
            </div>
          </section>
        );
      })}
      {libres.length > 0 && (
        <div className="pro-inline-form">
          <select
            className="pro-input"
            aria-label={t("sp.needs.module")}
            value={choix}
            onChange={(e) => setChoix(e.target.value)}
          >
            <option value="">{t("sp.needs.chooseModule")}</option>
            {libres.map((m) => (
              <option key={m.numero} value={m.numero}>
                {m.numero}. {nomModule(m)} — {t(m.mobilise ? "sp.needs.mobilised" : "sp.needs.notMobilised")}
              </option>
            ))}
          </select>
          <button type="button" className={btn(space, "soft", true)} disabled={!choix} onClick={ajouter}>
            {t("sp.needs.add")}
          </button>
        </div>
      )}
      {besoins.length === 0 && <p className="pro-sub">{t("sp.needs.none")}</p>}
    </div>
  );
}

/* ---------------------------------------------------------------- main courante */

function MainCouranteVue({ plan }: { plan: Plan }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const [categorie, setCategorie] = useState<CategorieMainCourante | "toutes">("toutes");
  const [page, setPage] = useState(0);
  const mc = useMainCourante(plan.id, categorie === "toutes" ? null : categorie, MAIN_COURANTE_PAGE, page * MAIN_COURANTE_PAGE);
  const data = mc.data;
  const pages = data ? Math.max(1, Math.ceil(data.total / MAIN_COURANTE_PAGE)) : 1;

  function filtrer(valeur: CategorieMainCourante | "toutes") {
    setCategorie(valeur);
    setPage(0);
  }

  return (
    <>
      <p className="pro-sub">{t("sp.mc.lead")}</p>
      <Chips<CategorieMainCourante | "toutes">
        label={t("sp.mc.filter")}
        value={categorie}
        onChange={filtrer}
        options={[
          { value: "toutes", label: t("sp.mc.all") },
          ...CATEGORIES_MAIN_COURANTE.map((c) => ({ value: c, label: t(`sp.mc.cat.${c}`) })),
        ]}
      />
      {mc.error && <ErreurChargement message={mc.error} onReload={mc.reload} />}
      {!data && !mc.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {data && (
        <>
          {data.exercice && <p className="pro-banner tone-info is-compact">{t("sp.mc.exercise")}</p>}
          <p className="pro-sub" aria-live="polite">{t("sp.mc.count", { n: data.total })}</p>
          {data.entrees.length === 0 ? (
            <Empty>{t("sp.mc.empty")}</Empty>
          ) : (
            <ol className="op-journal suivi-journal">
              {data.entrees.map((e) => (
                <li key={e.id} className={`is-${e.categorie}`}>
                  <time className="op-journal__when" dateTime={e.date}>
                    {formatDateTime(e.date, lang)} · {t(`sp.mc.cat.${e.categorie}`)}
                  </time>
                  <strong>{e.titre}</strong>
                  <span>{e.libelle}</span>
                  <small className="pro-sub">
                    {e.acteur}
                    {e.module_numero !== null && ` · ${t("sp.moduleN", { n: e.module_numero })}`}
                    {e.territoire && ` · ${e.territoire.nom}`}
                  </small>
                </li>
              ))}
            </ol>
          )}
          {pages > 1 && (
            <div className="s3-actions suivi-pages">
              <button type="button" className={btn(space, "soft", true)} disabled={page === 0} onClick={() => setPage(page - 1)}>
                {t("sp.mc.newer")}
              </button>
              <span className="pro-sub">{t("sp.mc.page", { n: page + 1, total: pages })}</span>
              <button type="button" className={btn(space, "soft", true)} disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>
                {t("sp.mc.older")}
              </button>
            </div>
          )}
        </>
      )}
    </>
  );
}

/* ---------------------------------------------------------------- modules mobilisés : en attente puis engagés (L1) */

type Sens = "engager" | "attente";

/** Motifs posés par le serveur lui-même (Protection civile au déclenchement, renfort accepté) : sans précision. */
const MOTIFS_AUTOMATIQUES = ["premier_sur_le_terrain", "renfort_accepte"];

/** Libellé traduit du motif du dernier changement d'état (prédéfini ou automatique), suivi de la précision. */
function motifEtat(t: (cle: string) => string, m: Plan["modules"][number]): string {
  if (!m.etat_motif_code) return m.etat_motif ?? "";
  const libelle = t(`sp.mod.etatMotif.${m.etat_motif_code}`);
  if (MOTIFS_AUTOMATIQUES.includes(m.etat_motif_code)) return libelle;
  return [libelle, precisionDuMotif(m.etat_motif)].filter(Boolean).join(" : ");
}

/** Modules du plan : libérés barrés ; « en attente » (le module se prépare) ou « engagé » sur le terrain, avec le
 *  motif du dernier changement ; ancien module ajouté par l'autorité (D42, retiré) marqué « supplémentaire ». Le PCF
 *  d'un module (`pilotable`) l'engage ou le remet en attente. */
export function ModulesMobilises({ plan }: { plan: Plan }) {
  const { t, tc, lang } = useI18n();
  const space = useSpace();
  const referentiel = useReferentiel();
  const [action, setAction] = useState<{ numero: number; nom: string; sens: Sens } | null>(null);
  const nomArabe = new Map((referentiel.data?.modules ?? []).map((m) => [m.numero, m.nom_arabe]));
  const nom = (numero: number, defaut: string) => (lang === "ar" && nomArabe.get(numero)) || defaut;
  const actif = plan.etat === "declenche";
  return (
    <>
      <ul className="suivi-modules">
        {plan.modules.map((m) => (
          <li key={m.numero} className={m.libere_le ? "is-free" : ""}>
            <span title={m.autorite ? `PCF : ${tc(m.autorite)}` : undefined}>
              <strong>{m.numero}.</strong> {nom(m.numero, m.nom)}
            </span>
            {m.libere_le ? (
              <Badge tone="neutral">{t("sp.mod.freed")}</Badge>
            ) : enAttente(m) ? (
              <Badge tone="warning">{t("sp.mod.etat.attente")}</Badge>
            ) : (
              <Badge tone="success">{t("sp.mod.etat.engage")}</Badge>
            )}
            {m.supplementaire && <Badge tone="info">{t("sp.mod.extra")}</Badge>}
            {actif && m.pilotable && !m.libere_le && (
              <button
                type="button"
                className={btn(space, enAttente(m) ? "primary" : "soft", true)}
                onClick={() => setAction({ numero: m.numero, nom: nom(m.numero, m.nom), sens: enAttente(m) ? "engager" : "attente" })}
              >
                {t(enAttente(m) ? "sp.mod.engager" : "sp.mod.attente")}
              </button>
            )}
            {!m.libere_le && (m.etat_motif_code || m.etat_motif) && (
              <small className="pro-sub suivi-texte">
                {t(enAttente(m) ? "sp.mod.reasonAttente" : "sp.mod.reasonEngage")} : {motifEtat(t, m)}
                {m.etat_le && ` · ${formatDateTime(m.etat_le, lang)}`}
              </small>
            )}
            {m.supplementaire && m.motif && (
              <small className="pro-sub suivi-texte">
                {t("sp.mod.reason")} :{" "}
                {m.motif_code
                  ? [t(`sp.mod.motif.${m.motif_code}`), precisionDuMotif(m.motif)].filter(Boolean).join(" : ")
                  : m.motif}
              </small>
            )}
          </li>
        ))}
      </ul>
      {actif && plan.modules.some((m) => m.pilotable && enAttente(m)) && (
        <p className="pro-sub">{t("sp.mod.attenteInfo")}</p>
      )}
      {action && <EngagementDialog plan={plan} {...action} onClose={() => setAction(null)} />}
    </>
  );
}

/** Le PCF engage son module sur le terrain, ou le remet en attente : motif prédéfini et précision dictable. */
function EngagementDialog({ plan, numero, nom, sens, onClose }: { plan: Plan; numero: number; nom: string; sens: Sens; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [motif, setMotif] = useState("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const motifs: readonly string[] = sens === "engager" ? MOTIFS_ENGAGEMENT : MOTIFS_ATTENTE;

  async function submit(e: FormEvent) {
    e.preventDefault();
    const invalide = erreurMotif(motif, precision);
    if (invalide === "choisir") {
      setErreur(t("sp.mod.reasonError"));
      return;
    }
    if (invalide === "preciser") {
      setErreur(t("sp.mod.precisionError", { min: PRECISION_AUTRE_MIN, max: PRECISION_MOTIF_MAX }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      if (sens === "engager") await suiviPlanActions.engagerModule(plan.id, numero, motif as MotifEngagement, precision.trim());
      else await suiviPlanActions.mettreEnAttente(plan.id, numero, motif as MotifAttente, precision.trim());
      notify(t(sens === "engager" ? "sp.mod.engageDone" : "sp.mod.attenteDone", { n: numero }));
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={t(sens === "engager" ? "sp.mod.engagerTitle" : "sp.mod.attenteTitle", { n: numero, nom })}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="submit" form="engagement-form" className={btn(space, "primary")} disabled={pending}>
            {pending ? t("sp.sending") : t(sens === "engager" ? "sp.mod.engager" : "sp.mod.attente")}
          </button>
        </div>
      }
    >
      <form id="engagement-form" className="pro-form" onSubmit={submit} noValidate>
        <p className="pro-sub is-wide">{t(sens === "engager" ? "sp.mod.engagerLead" : "sp.mod.attenteLead")}</p>
        <Field label={t("sp.mod.reason")} hint={t("sp.mod.reasonHint")} wide>
          <Chips<string>
            label={t("sp.mod.reason")}
            value={motif}
            onChange={setMotif}
            options={motifs.map((code) => ({ value: code, label: t(`sp.mod.etatMotif.${code}`) }))}
          />
        </Field>
        <Field
          label={t(motif === "autre" ? "sp.mod.precisionAutre" : "sp.mod.precision")}
          hint={t("sp.mod.precisionHint", { max: PRECISION_MOTIF_MAX })}
          wide
        >
          <TexteDictable rows={2} maxLength={PRECISION_MOTIF_MAX} value={precision} onChange={setPrecision} />
        </Field>
        {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      </form>
    </Drawer>
  );
}
