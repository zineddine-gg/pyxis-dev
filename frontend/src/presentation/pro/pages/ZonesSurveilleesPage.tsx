// Zones surveillées (OC-12 C3, D29) : état de surveillance des zones à risque, posé par la Protection civile.
// 1. la liste des zones que le compte lit (modules et autorités du territoire), filtrée par état (par défaut :
//    surveillées et interdites), avec leurs cercles sur la carte ;
// 2. le détail d'une zone (?zone=, lien d'une notification) : état, motif, historique des changements et, pour la
//    Protection civile, les signalements reçus dans la zone (sans rien du citoyen) ;
// 3. le PCO de la Protection civile du territoire de la zone change son état avec un motif prédéfini et une précision
//    dictée (`peut_modifier`) ; l'écran envoie l'état qu'il affiche : si la zone a changé entre-temps, le serveur refuse
//    (409) et l'écran propose de recharger ;
// 4. le détail montre la carte de la zone (cercle coloré selon l'état) ; le PCO de la Protection civile ou du module 2
//    y envoie ses agents disponibles avec une mission prédéfinie (`peut_envoyer_agents`) et suit leurs missions et
//    comptes rendus (`peut_suivre_missions`).

import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import { useI18n } from "../../../application/i18n";
import {
  surveillanceActions,
  useSignalementsZone,
  useZoneSurveillance,
  useZonesSurveillance,
} from "../../../application/surveillance";
import { errorMessage } from "../../../application/useAsync";
import { ApiError } from "../../../data/http";
import { MESURES_INTERDICTION } from "../../../domain/interdiction";
import {
  ETATS_SURVEILLANCE,
  MOTIFS_LEVEE,
  MOTIF_ETAT_MAX,
  MOTIF_ETAT_MIN,
  motifsPour,
  SIGNALEMENTS_ZONE_PAGE,
  type EtatSurveillance,
  type FiltreSurveillance,
  type ZoneSurveillance,
  type ZoneSurveillanceDetail,
} from "../../../domain/surveillance";
import TexteDictable from "../../components/TexteDictable";
import { formatDateTime } from "../../format";
import { btn, useSpace } from "../space";
import { CarteZone, EnvoyerAgents, MissionsZoneVue } from "../missionsZone";
import { COULEUR_ETAT, empriseDeZone, motifTexte, TONE_ETAT } from "../zonesSurveillance";
import { ErreurChargement } from "../suiviPlan";
import { useToast } from "../useToast";
import { Badge, Chips, Dl, Drawer, Empty, Field, Legend, PageHead, ProMap, type MapZone } from "../ui";
import "../suivi.css";
const FILTRES: FiltreSurveillance[] = ["actives", "interdite", "surveillee", "normale"];

export default function ZonesSurveilleesPage() {
  const { t, lang } = useI18n();
  const [params, setParams] = useSearchParams();
  const [filtre, setFiltre] = useState<FiltreSurveillance>("actives");
  const zones = useZonesSurveillance(filtre);
  const zoneId = Number(params.get("zone")) || null;
  const liste = zones.data ?? [];
  const ouvrir = (id: number) => setParams({ zone: String(id) });

  const cercles: MapZone[] = liste
    .filter((z) => z.latitude !== null && z.longitude !== null && z.rayon_m)
    .map((z) => ({
      id: `zs-${z.zone_id}`,
      pos: [z.latitude as number, z.longitude as number],
      radius: z.rayon_m as number,
      color: COULEUR_ETAT[z.etat],
      label: z.libelle,
      sub: `${t(`zs.etat.${z.etat}`)} · ${z.territoire}`,
      solid: z.etat === "interdite",
      onClick: () => ouvrir(z.zone_id),
    }));

  return (
    <div className="rc-page">
      <PageHead title={t("zs.title")} lead={t("zs.lead")} leadPlus={<p>{t("zs.leadPlus")}</p>} />
      <Chips<FiltreSurveillance>
        label={t("zs.filter")}
        value={filtre}
        onChange={setFiltre}
        options={FILTRES.map((f) => ({ value: f, label: t(`zs.filtre.${f}`) }))}
      />
      {zones.error && <ErreurChargement message={zones.error} onReload={zones.reload} />}
      {!zones.data && !zones.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {zones.data && liste.length === 0 && <Empty>{t(`zs.empty.${filtre}`)}</Empty>}

      {cercles.length > 0 && (
        <details className="pro-plus">
          <summary>{t("zs.map", { n: cercles.length })}</summary>
          <div className="map-legend-row">
            <Legend items={ETATS_SURVEILLANCE.map((e) => ({ color: COULEUR_ETAT[e], label: t(`zs.etat.${e}`) }))} />
          </div>
          <ProMap points={[]} zones={cercles} height={360} fit />
        </details>
      )}

      {liste.length > 0 && (
        <ul className="op-list">
          {liste.map((z) => (
            <li key={z.zone_id}>
              <button type="button" className={`op-row grav-${z.etat === "interdite" ? 4 : z.etat === "surveillee" ? 3 : 1}`} onClick={() => ouvrir(z.zone_id)}>
                <span className="op-row__main">
                  <span className="op-row__ref">
                    {z.territoire} · {t(`zr.type.${z.type_code}`)}
                  </span>
                  <strong>{z.libelle}</strong>
                  {z.motif && <span className="op-row__desc">{motifTexte(t, z.motif_code, z.precision, z.motif)}</span>}
                  {z.modifie_le && (
                    <span className="op-row__meta">
                      {t("zs.changedBy", { who: z.modifie_par ?? "—", date: formatDateTime(z.modifie_le, lang) })}
                    </span>
                  )}
                </span>
                <span className="op-row__side">
                  <Badge tone={TONE_ETAT[z.etat]}>{t(`zs.etat.${z.etat}`)}</Badge>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {zoneId && <ZoneDrawer key={zoneId} zoneId={zoneId} onClose={() => setParams({})} />}
    </div>
  );
}

function ZoneDrawer({ zoneId, onClose }: { zoneId: number; onClose: () => void }) {
  const { t } = useI18n();
  const detail = useZoneSurveillance(zoneId);
  const z = detail.data;
  return (
    <Drawer title={z ? z.libelle : t("zs.title")} onClose={onClose}>
      {detail.error && <ErreurChargement message={detail.error} onReload={detail.reload} />}
      {!z && !detail.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {z && <ZoneDetail zone={z} onReload={detail.reload} />}
    </Drawer>
  );
}

function ZoneDetail({ zone: z, onReload }: { zone: ZoneSurveillanceDetail; onReload: () => void }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const [envoi, setEnvoi] = useState(false);
  const motif = motifTexte(t, z.motif_code, z.precision, z.motif);
  const emprise = z.rayon_m
    ? t("zr.radius", { t: z.territoire, r: (z.rayon_m / 1000).toLocaleString(undefined, { maximumFractionDigits: 1 }) })
    : t(z.territoire_type === "wilaya" ? "zr.wholeWilaya" : "zr.whole", { t: z.territoire });

  return (
    <div className="op-drawer suivi-detail">
      <div className="op-drawer__badges">
        <Badge tone={TONE_ETAT[z.etat]}>{t(`zs.etat.${z.etat}`)}</Badge>
        <Badge tone="neutral">{t(`zr.niveau.${z.niveau}`)}</Badge>
      </div>
      <section aria-label={t("zs.mapZone")}>
        <CarteZone zone={empriseDeZone(z)} />
      </section>
      {z.peut_envoyer_agents && (
        <div className="s3-actions">
          <button type="button" className={btn(space, z.etat === "interdite" ? "danger" : "primary")} onClick={() => setEnvoi(true)}>
            {t("zs.send")}
          </button>
        </div>
      )}
      {envoi && <EnvoyerAgents zone={z} onClose={() => setEnvoi(false)} />}
      <Dl
        items={[
          [t("zs.type"), t(`zr.type.${z.type_code}`)],
          [t("zs.area"), emprise],
          [t("zs.reason"), motif ? <span key="motif" className="suivi-texte">{motif}</span> : "—"],
          [t("zs.changed"), z.modifie_le ? t("zs.changedBy", { who: z.modifie_par ?? "—", date: formatDateTime(z.modifie_le, lang) }) : "—"],
        ]}
      />
      {z.interdiction_demandee && <p className="pro-banner tone-warning is-compact">{t("zs.banAsked")}</p>}
      {z.levee_demandee && <p className="pro-banner tone-info is-compact">{t("zs.liftAsked")}</p>}
      {z.peut_modifier || z.peut_interdire ? (
        <ChangerEtat key={`${z.etat}-${z.modifie_le ?? ""}-${z.interdiction_demandee}-${z.levee_demandee}`} zone={z} onReload={onReload} />
      ) : (
        <p className="pro-sub">{t("zs.readOnly")}</p>
      )}

      <h4>{t("zs.history", { n: z.historique.length })}</h4>
      {z.historique.length === 0 ? (
        <p className="pro-sub">{t("zs.historyNone")}</p>
      ) : (
        <ol className="op-journal">
          {z.historique.map((c) => (
            <li key={c.id}>
              <time className="op-journal__when" dateTime={c.cree_le}>
                {formatDateTime(c.cree_le, lang)} · {c.auteur}
              </time>
              <strong>
                {t(`zs.etat.${c.ancien_etat}`)} → {t(`zs.etat.${c.nouvel_etat}`)}
              </strong>
              <span className="suivi-texte">{motifTexte(t, c.motif_code, c.precision, c.motif)}</span>
            </li>
          ))}
        </ol>
      )}

      {z.peut_suivre_missions && <MissionsZoneVue zone={z} />}

      {z.peut_voir_signalements && <SignalementsZoneVue zone={z} />}
    </div>
  );
}

/** Action possible sur la zone : un nouvel état, ou une demande de la Protection civile au module 2. */
type ActionZone = EtatSurveillance | "demande" | "levee";

/** Ce que le compte peut faire (retour du test du 06/12) : la Protection civile passe la zone de normale à surveillée
 *  et retour, DEMANDE l'interdiction (zone surveillée) et sa levée ; le module 2 ferme l'accès (interdite, avec ses
 *  mesures) et le rouvre. */
function actionsPossibles(z: ZoneSurveillance): ActionZone[] {
  const actions: ActionZone[] = [];
  if (z.peut_modifier) {
    if (z.etat === "interdite") {
      if (!z.levee_demandee) actions.push("levee");
    } else {
      for (const e of ["normale", "surveillee"] as const) if (e !== z.etat) actions.push(e);
      if (z.etat === "surveillee" && !z.interdiction_demandee) actions.push("demande");
    }
  }
  if (z.peut_interdire) {
    const ajout: ActionZone[] = z.etat === "interdite" ? ["surveillee", "normale"] : ["interdite"];
    for (const a of ajout) if (!actions.includes(a)) actions.push(a);
  }
  return actions;
}

const motifsDe = (a: ActionZone): readonly string[] =>
  a === "demande" ? motifsPour("interdite") : a === "levee" ? MOTIFS_LEVEE : motifsPour(a);

/** Changer l'état ou demander : action, motif prédéfini et précision dictée (obligatoire pour « autre », 5 à 1 000
 *  caractères) ; mesures prédéfinies quand le module 2 ferme l'accès. */
function ChangerEtat({ zone: z, onReload }: { zone: ZoneSurveillance; onReload: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const autres = actionsPossibles(z);
  const [etat, setEtat] = useState<ActionZone | null>(null);
  const [motifCode, setMotifCode] = useState<string | null>(null);
  const [precision, setPrecision] = useState("");
  const [mesures, setMesures] = useState<string[]>([]);
  // Relecture des lots 0-1 : pendant un exercice, une fermeture de cette vraie zone se confirme réelle.
  const [reelle, setReelle] = useState(false);
  const fermeture = etat === "interdite" || etat === "demande";
  const confirmerReelle = fermeture && !!z.exercice_en_cours;
  const motifs = etat ? motifsDe(etat) : [];
  const choisirEtat = (valeur: ActionZone) => {
    setEtat(valeur);
    // Un motif d'un autre état ne vaut pas pour le nouveau.
    if (motifCode && !motifsDe(valeur).includes(motifCode)) setMotifCode(null);
  };
  const libelleAction = (a: ActionZone) =>
    a === "demande" ? t("zs.askBan") : a === "levee" ? t("zs.askLift") : a === "interdite" ? t("zs.closeAccess")
      : z.etat === "interdite" ? t("zs.reopenTo", { etat: t(`zs.etat.${a}`) }) : t(`zs.etat.${a}`);
  const [erreur, setErreur] = useState<string | null>(null);
  const [conflit, setConflit] = useState(false);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!etat) {
      setErreur(t("zs.chooseError"));
      return;
    }
    if (!motifCode) {
      setErreur(t("zs.motifError"));
      return;
    }
    const n = precision.trim().length;
    if ((motifCode === "autre" && n < MOTIF_ETAT_MIN) || n > MOTIF_ETAT_MAX) {
      setErreur(t("zs.precisionError", { min: MOTIF_ETAT_MIN, max: MOTIF_ETAT_MAX }));
      return;
    }
    if (etat === "interdite" && mesures.length === 0) {
      setErreur(t("zi.pro.errMeasures"));
      return;
    }
    if (confirmerReelle && !reelle) {
      setErreur(t("zs.reelleRequise"));
      return;
    }
    setPending(true);
    setErreur(null);
    setConflit(false);
    try {
      // L'état envoyé comme « actuel » est celui que l'écran affiche.
      if (etat === "demande") {
        await surveillanceActions.demanderInterdiction(z.zone_id, motifCode, precision.trim(), z.etat, confirmerReelle && reelle);
        notify(t("zs.banAskedOk"));
      } else if (etat === "levee") {
        await surveillanceActions.demanderLevee(z.zone_id, motifCode, precision.trim());
        notify(t("zs.liftAskedOk"));
      } else {
        await surveillanceActions.changer(z.zone_id, etat, motifCode, precision.trim(), z.etat, mesures, "",
          etat === "interdite" && confirmerReelle && reelle);
        notify(t("zs.changedOk", { etat: t(`zs.etat.${etat}`) }));
      }
    } catch (err) {
      setConflit(err instanceof ApiError && err.status === 409);
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form pro-callout" onSubmit={submit} noValidate>
      <strong className="is-wide">{t("zs.change")}</strong>
      <div className="pro-choice-grid is-wide" role="radiogroup" aria-label={t("zs.newState")}>
        {autres.map((valeur) => (
          <label key={valeur} className={`pro-choice${etat === valeur ? " is-active" : ""}`}>
            <input type="radio" name={`zs-etat-${z.zone_id}`} checked={etat === valeur} onChange={() => choisirEtat(valeur)} />
            <span>{libelleAction(valeur)}</span>
          </label>
        ))}
      </div>
      {etat && (
        <fieldset className="pro-fieldset is-wide">
          <legend className="pro-field__label">{t("zs.motifChoose")}</legend>
          <p className="pro-sub">{t("zs.motifHint")}</p>
          <div className="pro-choice-grid" role="radiogroup" aria-label={t("zs.motifChoose")}>
            {motifs.map((code) => (
              <label key={code} className={`pro-choice${motifCode === code ? " is-active" : ""}`}>
                <input type="radio" name={`zs-motif-${z.zone_id}`} checked={motifCode === code} onChange={() => setMotifCode(code)} />
                <span>{t(`zs.motif.${code}`)}</span>
              </label>
            ))}
          </div>
        </fieldset>
      )}
      {etat === "interdite" && (
        <fieldset className="pro-fieldset is-wide">
          <legend className="pro-field__label">{t("zi.pro.measuresChoose")}</legend>
          <div className="pro-choice-grid">
            {MESURES_INTERDICTION.map((code) => (
              <label key={code} className={`pro-choice${mesures.includes(code) ? " is-active" : ""}`}>
                <input type="checkbox" checked={mesures.includes(code)}
                  onChange={() => setMesures((l) => (l.includes(code) ? l.filter((m) => m !== code) : [...l, code]))} />
                <span>{t(`zi.mesure.${code}`)}</span>
              </label>
            ))}
          </div>
        </fieldset>
      )}
      {confirmerReelle && (
        <div className="pro-banner tone-warning is-compact is-wide">
          <p>{t("zs.reelleHint")}</p>
          <label className="pro-check">
            <input type="checkbox" checked={reelle} onChange={(ev) => setReelle(ev.target.checked)} />
            {t("zs.reelle")}
          </label>
        </div>
      )}
      <Field
        label={t(motifCode === "autre" ? "zs.precisionAutre" : "zs.precision")}
        hint={t("zs.precisionHint", { max: MOTIF_ETAT_MAX })}
        wide
      >
        <TexteDictable rows={3} maxLength={MOTIF_ETAT_MAX} value={precision} onChange={setPrecision} />
      </Field>
      {erreur && (
        <div className="pro-banner tone-danger is-compact is-wide suivi-erreur" role="alert">
          <span>{erreur}</span>
          {conflit && (
            <button type="button" className={btn(space, "soft", true)} onClick={onReload}>
              {t("sp.reload")}
            </button>
          )}
        </div>
      )}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, etat === "interdite" || etat === "demande" ? "danger" : "primary")} disabled={!etat || !motifCode || pending}>
          {pending ? t("sp.sending") : t("zs.confirm")}
        </button>
      </div>
    </form>
  );
}

/** Signalements reçus dans la zone (Protection civile seule) : sans nom, description, photo, adresse ni position. */
function SignalementsZoneVue({ zone: z }: { zone: ZoneSurveillanceDetail }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const [page, setPage] = useState(0);
  const sig = useSignalementsZone(z.zone_id, true, SIGNALEMENTS_ZONE_PAGE, page * SIGNALEMENTS_ZONE_PAGE);
  const data = sig.data;
  const pages = data ? Math.max(1, Math.ceil(data.total / SIGNALEMENTS_ZONE_PAGE)) : 1;

  return (
    <details className="pro-plus">
      <summary>
        {t("zs.reports", { n: z.signalements ?? 0, c: z.signalements_confirmes ?? 0 })}
      </summary>
      <p className="pro-sub">{t("zs.reportsPrivacy")}</p>
      {sig.error && <ErreurChargement message={sig.error} onReload={sig.reload} />}
      {!data && !sig.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {data && data.items.length === 0 && <Empty>{t("zs.reportsNone")}</Empty>}
      {data && data.items.length > 0 && (
        <div className="rc-table-wrap">
          <table className="rc-table">
            <caption className="suivi-sr">{t("zs.reportsTitle")}</caption>
            <thead>
              <tr>
                <th scope="col">{t("zs.ref")}</th>
                <th scope="col">{t("zs.type")}</th>
                <th scope="col">{t("zs.status")}</th>
                <th scope="col">{t("zs.date")}</th>
                <th scope="col">{t("zs.distance")}</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((s) => (
                <tr key={s.id}>
                  <td>
                    {s.reference}
                    <small className="pro-sub"> · {s.commune}</small>
                  </td>
                  <td>{s.type_libelle}</td>
                  <td>{t(`statut.${s.statut}`)}</td>
                  <td>{formatDateTime(s.cree_le, lang)}</td>
                  <td>{s.distance_m !== null ? t("zs.meters", { n: s.distance_m.toLocaleString() }) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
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
    </details>
  );
}
