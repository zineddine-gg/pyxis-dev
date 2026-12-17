// Zones interdites (OC-12 C4, D30) : le module 2 « Sécurité et ordre public » fait respecter les zones interdites par
// la Protection civile. Choix de l'application (aucun texte ne prévoit d'interdiction d'accès) :
// 1. la liste des zones interdites confiées au module 2 du territoire (en cours, ou toutes avec les levées), avec
//    leur carte ; la Protection civile (modules 1) les suit en lecture ;
// 2. le détail (?charge=, lien des notifications) : carte de la zone, motif, qui l'a interdite, état de la charge,
//    rappels, mesures en place ;
// 3. le PCO du module 2 la prend en charge en cochant ses mesures (choix prédéfinis) avec une précision dictée, puis
//    les met à jour ; la Protection civile en est prévenue ;
// 4. il envoie ses agents « Interdire l'accès » (missions de surveillance, D29) et suit leurs comptes rendus.
// Les droits sont vérifiés par le serveur ; l'écran n'affiche que ce qu'il permet (`peut_prendre`, etc.).

import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { useI18n } from "../../../application/i18n";
import { interdictionActions, useChargeInterdiction, useChargesInterdiction } from "../../../application/interdictions";
import { useZoneSurveillance } from "../../../application/surveillance";
import { errorMessage } from "../../../application/useAsync";
import {
  chargeOuverte,
  MESURES_INTERDICTION,
  PRECISION_CHARGE_MAX,
  type ChargeInterdiction,
  type EtatCharge,
  type MesureInterdiction,
} from "../../../domain/interdiction";
import TexteDictable from "../../components/TexteDictable";
import { formatDateTime } from "../../format";
import { CarteZone, EnvoyerAgents, MissionsZoneVue } from "../missionsZone";
import { useLienPro } from "../espacePlanEtat";
import { btn, useSpace } from "../space";
import { ErreurChargement } from "../suiviPlan";
import { useToast } from "../useToast";
import { Badge, Chips, Dl, Drawer, Empty, Field, Legend, PageHead, ProMap, type MapPoint, type MapZone, type Tone } from "../ui";
import { MAP_COLORS } from "../../couleurs";
import { motifTexte, type Emprise } from "../zonesSurveillance";
import "../suivi.css";

type Filtre = "ouvertes" | "toutes";
const TONE_CHARGE: Record<EtatCharge, Tone> = { a_prendre: "danger", prise: "success", levee: "neutral" };

const empriseDeCharge = (c: ChargeInterdiction): Emprise => ({
  id: c.zone_id,
  libelle: c.zone_libelle,
  etat: c.zone_etat,
  territoire: c.zone_territoire,
  territoireType: c.zone_territoire_type,
  latitude: c.latitude,
  longitude: c.longitude,
  rayon_m: c.rayon_m,
  territoire_latitude: c.territoire_latitude,
  territoire_longitude: c.territoire_longitude,
});

export default function ZonesInterditesPage() {
  const { t, lang } = useI18n();
  const [params, setParams] = useSearchParams();
  const [filtre, setFiltre] = useState<Filtre>("ouvertes");
  const charges = useChargesInterdiction(filtre === "ouvertes");
  const chargeId = Number(params.get("charge")) || null;
  const liste = charges.data ?? [];
  const ouvrir = (id: number) => setParams({ charge: String(id) });

  const couleur = (c: ChargeInterdiction) => (chargeOuverte(c) ? MAP_COLORS.interdite : MAP_COLORS.neutral);
  const cercles: MapZone[] = [];
  const points: MapPoint[] = [];
  for (const c of liste) {
    const sub = `${t(`zi.etat.${c.etat}`)} · ${t("zi.pro.for", { t: c.territoire })}`;
    if (c.latitude !== null && c.longitude !== null && c.rayon_m) {
      cercles.push({ id: `c-${c.id}`, pos: [c.latitude, c.longitude], radius: c.rayon_m, color: couleur(c), label: c.zone_libelle, sub, solid: true, onClick: () => ouvrir(c.id) });
    } else if (c.territoire_latitude !== null && c.territoire_longitude !== null) {
      points.push({ id: `p-${c.id}`, pos: [c.territoire_latitude, c.territoire_longitude], color: couleur(c), label: c.zone_libelle, sub, size: 10, onClick: () => ouvrir(c.id) });
    }
  }

  return (
    <div className="rc-page">
      <PageHead title={t("zi.pro.title")} lead={t("zi.pro.lead")} leadPlus={<p>{t("zi.pro.leadPlus")}</p>} />
      <Chips<Filtre>
        label={t("zi.pro.filter")}
        value={filtre}
        onChange={setFiltre}
        options={(["ouvertes", "toutes"] as Filtre[]).map((f) => ({ value: f, label: t(`zi.pro.filtre.${f}`) }))}
      />
      {charges.error && <ErreurChargement message={charges.error} onReload={charges.reload} />}
      {!charges.data && !charges.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {charges.data && liste.length === 0 && <Empty>{t(`zi.pro.empty.${filtre}`)}</Empty>}

      {cercles.length + points.length > 0 && (
        <details className="pro-plus" open>
          <summary>{t("zi.pro.map", { n: cercles.length + points.length })}</summary>
          <div className="map-legend-row">
            <Legend
              items={[
                { color: MAP_COLORS.interdite, label: t("zi.legend") },
                ...(filtre === "toutes" ? [{ color: MAP_COLORS.neutral, label: t("zi.etat.levee") }] : []),
              ]}
            />
          </div>
          <ProMap points={points} zones={cercles} height={340} fit />
        </details>
      )}

      {liste.length > 0 && (
        <ul className="op-list">
          {liste.map((c) => (
            <li key={c.id}>
              <button type="button" className={`op-row grav-${c.etat === "a_prendre" ? 4 : c.etat === "prise" ? 2 : 1}`} onClick={() => ouvrir(c.id)}>
                <span className="op-row__main">
                  <span className="op-row__ref">
                    {t("zi.pro.for", { t: c.territoire })} · {t(`zr.type.${c.zone_type_code}`)}
                  </span>
                  <strong>{c.zone_libelle}</strong>
                  <span className="op-row__desc">{t("zi.pro.charge")}</span>
                  <span className="op-row__meta">
                    {t("zi.pro.confiee", { who: c.confiee_par, date: formatDateTime(c.cree_le, lang) })}
                    {c.missions_ouvertes > 0 && ` · ${t("zi.pro.missions", { n: c.missions_ouvertes })}`}
                  </span>
                </span>
                <span className="op-row__side">
                  <Badge tone={TONE_CHARGE[c.etat]}>{t(`zi.etat.${c.etat}`)}</Badge>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {chargeId && <ChargeDrawer key={chargeId} chargeId={chargeId} onClose={() => setParams({})} />}
    </div>
  );
}

function ChargeDrawer({ chargeId, onClose }: { chargeId: number; onClose: () => void }) {
  const { t } = useI18n();
  const detail = useChargeInterdiction(chargeId);
  const c = detail.data;
  return (
    <Drawer title={c ? c.zone_libelle : t("zi.pro.title")} onClose={onClose}>
      {detail.error && <ErreurChargement message={detail.error} onReload={detail.reload} />}
      {!c && !detail.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {c && <ChargeDetail charge={c} />}
    </Drawer>
  );
}

function ChargeDetail({ charge: c }: { charge: ChargeInterdiction }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const [envoi, setEnvoi] = useState(false);
  // La surveillance de la zone : envoyer des agents (PCO des modules 1 et 2) et suivre leurs missions.
  const zone = useZoneSurveillance(chargeOuverte(c) ? c.zone_id : null);
  const z = zone.data;
  const emprise = c.rayon_m
    ? t("zr.radius", { t: c.zone_territoire, r: (c.rayon_m / 1000).toLocaleString(undefined, { maximumFractionDigits: 1 }) })
    : t(c.zone_territoire_type === "wilaya" ? "zr.wholeWilaya" : "zr.whole", { t: c.zone_territoire });
  const motif = motifTexte(t, c.motif_code, null, c.motif);
  // Étapes de la charge, dans l'ordre : interdite, rappel, retard signalé, prise en charge, levée.
  const suivi: string[] = [t("zi.pro.confiee", { who: c.confiee_par, date: formatDateTime(c.cree_le, lang) })];
  if (c.relance_le) suivi.push(t("zi.pro.relance", { date: formatDateTime(c.relance_le, lang) }));
  if (c.retard_le) suivi.push(t("zi.pro.retard", { date: formatDateTime(c.retard_le, lang) }));
  if (c.prise_par && c.prise_le) suivi.push(t("zi.pro.prise", { who: c.prise_par, date: formatDateTime(c.prise_le, lang) }));
  // Dans l'espace du plan, la zone s'ouvre dans la vue de l'espace (sans en sortir).
  const lien = useLienPro();
  if (c.levee_le)
    suivi.push(t("zi.pro.levee", { date: formatDateTime(c.levee_le, lang), etat: t(`zs.etat.${c.levee_etat ?? "normale"}`) }));

  return (
    <div className="op-drawer suivi-detail">
      <div className="op-drawer__badges">
        <Badge tone={TONE_CHARGE[c.etat]}>{t(`zi.etat.${c.etat}`)}</Badge>
        <Badge tone="neutral">{t("zi.pro.for", { t: c.territoire })}</Badge>
      </div>
      <section aria-label={t("zs.mapZone")}>
        <CarteZone zone={empriseDeCharge(c)} />
      </section>
      {z && chargeOuverte(c) && (
        <div className="s3-actions">
          {z.peut_envoyer_agents && (
            <button type="button" className={btn(space, "danger")} onClick={() => setEnvoi(true)}>
              {t("zi.pro.send")}
            </button>
          )}
          {lien("zones-surveillees", `?zone=${c.zone_id}`) && (
            <Link className={btn(space, "soft")} to={lien("zones-surveillees", `?zone=${c.zone_id}`)!}>
              {t("zi.pro.openZone")}
            </Link>
          )}
        </div>
      )}
      {envoi && z && <EnvoyerAgents zone={z} missionInitiale="interdire_acces" onClose={() => setEnvoi(false)} />}
      <Dl
        items={[
          [t("zi.pro.territory"), c.territoire],
          [t("zi.pro.type"), t(`zr.type.${c.zone_type_code}`)],
          [t("zi.pro.area"), emprise],
          [t("zi.pro.reason"), motif ? <span key="motif" className="suivi-texte">{motif}</span> : "—"],
          [t("zi.pro.agents"), String(c.missions_ouvertes)],
        ]}
      />
      <h4>{t("zi.pro.history")}</h4>
      <ol className="op-journal">
        {suivi.map((texte) => (
          <li key={texte}>
            <span>{texte}</span>
          </li>
        ))}
      </ol>

      <h4>{t("zi.pro.mesures")}</h4>
      {c.mesures.length === 0 ? (
        <p className="pro-sub">{t("zi.pro.mesuresNone")}</p>
      ) : (
        <>
          <ul>
            {c.mesures.map((m) => (
              <li key={m}>{t(`zi.mesure.${m}`)}</li>
            ))}
          </ul>
          {c.precision && <p className="suivi-texte">{c.precision}</p>}
          {c.mesures_le && <p className="pro-sub">{formatDateTime(c.mesures_le, lang)}</p>}
        </>
      )}

      {c.peut_prendre ? (
        <PriseForm key={`${c.etat}-${c.mesures_le ?? ""}`} charge={c} />
      ) : (
        <p className="pro-sub">{chargeOuverte(c) ? t("zi.pro.readOnly") : t("zi.pro.closed")}</p>
      )}

      {z && z.peut_suivre_missions && <MissionsZoneVue zone={z} />}
    </div>
  );
}

/** Le PCO du module 2 coche ses mesures (au moins une) et dicte une précision (1 000 caractères au plus). */
function PriseForm({ charge: c }: { charge: ChargeInterdiction }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const premiere = c.etat === "a_prendre";
  const [mesures, setMesures] = useState<MesureInterdiction[]>(c.mesures);
  const [precision, setPrecision] = useState(c.precision ?? "");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const basculer = (m: MesureInterdiction) => setMesures((l) => (l.includes(m) ? l.filter((x) => x !== m) : [...l, m]));

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (mesures.length === 0) {
      setErreur(t("zi.pro.errMeasures"));
      return;
    }
    if (precision.trim().length > PRECISION_CHARGE_MAX) {
      setErreur(t("zi.pro.errPrecision", { max: PRECISION_CHARGE_MAX }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await interdictionActions.prendre(c.id, mesures, precision.trim());
      notify(t(premiere ? "zi.pro.takeOk" : "zi.pro.updateOk"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form pro-callout" onSubmit={submit} noValidate>
      <strong className="is-wide">{t(premiere ? "zi.pro.take" : "zi.pro.update")}</strong>
      <fieldset className="pro-fieldset is-wide">
        <legend className="pro-field__label">{t("zi.pro.measuresChoose")}</legend>
        <div className="pro-choice-grid">
          {MESURES_INTERDICTION.map((m) => (
            <label key={m} className={`pro-choice${mesures.includes(m) ? " is-active" : ""}`}>
              <input type="checkbox" checked={mesures.includes(m)} onChange={() => basculer(m)} />
              <span>{t(`zi.mesure.${m}`)}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <Field label={t("zi.pro.precision")} hint={t("zi.pro.precisionHint", { max: PRECISION_CHARGE_MAX })} wide>
        <TexteDictable rows={3} maxLength={PRECISION_CHARGE_MAX} value={precision} onChange={setPrecision} />
      </Field>
      {erreur && (
        <p className="pro-banner tone-danger is-compact is-wide" role="alert">
          {erreur}
        </p>
      )}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, premiere ? "danger" : "primary")} disabled={pending || mesures.length === 0}>
          {pending ? t("sp.sending") : t(premiere ? "zi.pro.take" : "zi.pro.update")}
        </button>
      </div>
    </form>
  );
}
