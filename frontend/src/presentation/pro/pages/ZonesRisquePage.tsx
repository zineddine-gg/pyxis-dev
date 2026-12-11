// Zones à risque de la wilaya (D15 ; canevas communal 01.ب et 11-01) : carte, filtres par type et par niveau,
// sources de chaque zone. Tous les comptes consultent ; le secrétaire général ajoute, modifie ou retire
// (avec un motif) les zones de sa commune, ou de sa wilaya et de ses communes.

import { useState, type FormEvent } from "react";
import { useI18n } from "../../../application/i18n";
import { useTerritoiresGeres, useZonesRisque, zoneActions } from "../../../application/sprint3";
import { errorMessage } from "../../../application/useAsync";
import type { Coords } from "../../../domain/geo";
import {
  COULEUR_RISQUE,
  erreursZone,
  NIVEAUX_RISQUE,
  RAYON_MAX,
  RAYON_MIN,
  TYPES_RISQUE,
  type NiveauRisque,
  type SourceZone,
  type TerritoireGere,
  type ZoneRisque,
  type ZoneRisqueIn,
} from "../../../domain/risques";
import TexteDictable from "../../components/TexteDictable";
import { ReasonDialog } from "../dialogs";
import { btn, useSpace } from "../space";
import { useToast } from "../useToast";
import { Badge, Chips, Drawer, Empty, Field, Legend, PageHead, ProMap, type MapZone, type Tone } from "../ui";

const TONE_NIVEAU: Record<NiveauRisque, Tone> = { eleve: "danger", moyen: "warning", faible: "info" };

export default function ZonesRisquePage() {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [retirees, setRetirees] = useState(false);
  const zones = useZonesRisque(retirees);
  const geres = useTerritoiresGeres();
  const peutAjouter = (geres.data ?? []).length > 0;
  const [type, setType] = useState("tous");
  const [niveau, setNiveau] = useState("tous");
  const [commune, setCommune] = useState("toutes");
  const [ouverte, setOuverte] = useState<number | null>(null);
  const [form, setForm] = useState<ZoneRisque | "nouvelle" | null>(null);
  const [retrait, setRetrait] = useState<ZoneRisque | null>(null);

  const toutes = zones.data ?? [];
  const typeDe = (code: string) => t(`zr.type.${code}`);
  const presents = TYPES_RISQUE.filter((c) => toutes.some((z) => z.type_code === c));
  const communes = [...new Set(toutes.map((z) => z.territoire))].sort((a, b) => a.localeCompare(b));
  const rows = toutes.filter((z) =>
    (type === "tous" || z.type_code === type) && (niveau === "tous" || z.niveau === niveau)
    && (commune === "toutes" || z.territoire === commune || z.communes.includes(commune)));
  const cercles: MapZone[] = rows
    .filter((z) => z.actif && z.latitude !== null && z.longitude !== null && z.rayon_m)
    .map((z) => ({
      id: `zone-${z.id}`,
      pos: [z.latitude as number, z.longitude as number],
      radius: z.rayon_m as number,
      color: COULEUR_RISQUE[z.type_code] ?? "#64748b",
      label: z.libelle,
      sub: `${typeDe(z.type_code)} · ${t(`zr.niveau.${z.niveau}`)}`,
      solid: true,
      onClick: () => {
        setOuverte(z.id);
        document.getElementById(`zone-${z.id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
      },
    }));
  const etendues = rows.filter((z) => z.actif && z.rayon_m === null);
  const emprise = (z: ZoneRisque) =>
    z.rayon_m ? t("zr.radius", { t: z.territoire, r: (z.rayon_m / 1000).toLocaleString(undefined, { maximumFractionDigits: 1 }) })
      : t(z.territoire_type === "wilaya" ? "zr.wholeWilaya" : "zr.whole", { t: z.territoire });

  return (
    <div className="rc-page">
      <PageHead
        title={t("zr.title")}
        lead={t("zr.leadShort")}
        actions={peutAjouter && (
          <button type="button" className={btn(space, "primary")} onClick={() => setForm("nouvelle")}>+ {t("zr.add")}</button>
        )}
      />
      <details className="pro-plus">
        <summary>{t("ux3.moreDetails")}</summary>
        <p className="pro-sub">{t("zr.lead")}</p>
      </details>
      {zones.error && <p className="pro-banner tone-danger is-compact">{zones.error}</p>}

      <Chips<string>
        label={t("zr.type")}
        value={type}
        onChange={setType}
        options={[{ value: "tous", label: t("zr.all"), count: toutes.length }, ...presents.map((c) => ({
          value: c, label: typeDe(c), count: toutes.filter((z) => z.type_code === c).length,
        }))]}
      />
      {/* Niveau et commune : filtres d'appoint, repliés (ouverts d'office si l'un d'eux est actif). */}
      <details className="pro-plus" open={niveau !== "tous" || commune !== "toutes"}>
        <summary>{t("zr.moreFilters")}</summary>
        <Chips<string>
          label={t("zr.level")}
          value={niveau}
          onChange={setNiveau}
          options={[{ value: "tous", label: t("zr.all") }, ...NIVEAUX_RISQUE.map((n) => ({ value: n, label: t(`zr.niveau.${n}`) }))]}
        />
        {communes.length > 1 && (
          <Field label={t("zr.commune")}>
            <select className="pro-input" value={commune} onChange={(e) => setCommune(e.target.value)}>
              <option value="toutes">{t("zr.allCommunes")}</option>
              {communes.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </Field>
        )}
      </details>

      <div className="map-legend-row">
        <Legend items={presents.map((c) => ({ color: COULEUR_RISQUE[c], label: typeDe(c) }))} />
      </div>
      <ProMap points={[]} zones={cercles} height={420} fit={cercles.length > 0} />
      <details className="pro-plus">
        <summary>{t("zr.whyCircles")}</summary>
        <p className="pro-sub zr-note">{t("zr.indicative")}</p>
      </details>

      {/* Zones sans cercle (toute une commune) : un seul bloc replié au lieu d'une bannière par zone. */}
      {etendues.length > 0 && (
        <details className="pro-plus">
          <summary>{t("zr.wholeZones", { n: etendues.length })}</summary>
          <ul className="pro-list">
            {etendues.map((z) => (
              <li key={z.id}>
                <strong>{z.libelle}</strong> <span>{emprise(z)} — {z.description}</span>
              </li>
            ))}
          </ul>
        </details>
      )}

      {zones.data && rows.length === 0 && <Empty>{t("zr.empty")}</Empty>}
      <ul className="zr-list">
        {rows.map((z) => (
          <li key={z.id} id={`zone-${z.id}`} className={`zr-card${z.actif ? "" : " is-retired"}${ouverte === z.id ? " is-open" : ""}`}>
            <div className="zr-card__head">
              <span className="zr-dot" style={{ background: COULEUR_RISQUE[z.type_code] }} aria-hidden="true" />
              <strong>{z.libelle}</strong>
              <Badge tone={TONE_NIVEAU[z.niveau]}>{t(`zr.niveau.${z.niveau}`)}</Badge>
              {!z.actif && <Badge tone="neutral">{t("zr.retired")}</Badge>}
            </div>
            <p className="pro-sub">{typeDe(z.type_code)} · {emprise(z)}</p>
            {!z.actif && z.motif_retrait && <p className="pro-sub">{t("zr.withdrawLabel")} : {z.motif_retrait}</p>}
            {/* Description, communes et sources : repliées ; un clic sur le cercle de la carte ouvre la zone. */}
            <details open={ouverte === z.id}>
              <summary>{t("zr.details")} · {z.reference ? t("zr.reference") : t("zr.byUser", { n: z.cree_par ?? "—" })}</summary>
              <p>{z.description}</p>
              {z.communes.length > 0 && <p className="pro-sub">{t("zr.communes")} : {z.communes.join(", ")}</p>}
              <p className="pro-sub"><strong>{t("zr.sources")} ({z.sources.length})</strong></p>
              <ul className="zr-sources">
                {z.sources.map((s, i) => (
                  <li key={i}>{s.url ? <a href={s.url} target="_blank" rel="noreferrer noopener">{s.titre}</a> : s.titre}</li>
                ))}
              </ul>
            </details>
            {z.peut_gerer && (
              <div className="s3-inline">
                <button type="button" className={btn(space, "soft", true)} onClick={() => setForm(z)}>{t("zr.edit")}</button>
                <button type="button" className={btn(space, "soft", true)} onClick={() => setRetrait(z)}>{t("zr.withdraw")}</button>
              </div>
            )}
          </li>
        ))}
      </ul>

      {peutAjouter && (
        <label className="zr-retired-toggle">
          <input type="checkbox" checked={retirees} onChange={(e) => setRetirees(e.target.checked)} /> {t("zr.showRetired")}
        </label>
      )}

      {form && geres.data && (
        <ZoneForm zone={form === "nouvelle" ? null : form} territoires={geres.data} onClose={() => setForm(null)} />
      )}
      {retrait && (
        <ReasonDialog
          title={`${t("zr.withdraw")} — ${retrait.libelle}`}
          label={t("zr.withdrawLabel")}
          confirmLabel={t("zr.withdraw")}
          danger
          onConfirm={async (motif) => {
            await zoneActions.retirer(retrait.id, motif);
            notify(t("zr.withdrawn"));
          }}
          onClose={() => setRetrait(null)}
        />
      )}
    </div>
  );
}

function ZoneForm({ zone, territoires, onClose }: { zone: ZoneRisque | null; territoires: TerritoireGere[]; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const premier = territoires.find((x) => x.type === "commune") ?? territoires[0];
  const [data, setData] = useState<ZoneRisqueIn>(() => zone
    ? {
        territoire_id: zone.territoire_id, type_code: zone.type_code, niveau: zone.niveau, libelle: zone.libelle,
        description: zone.description, latitude: zone.latitude, longitude: zone.longitude, rayon_m: zone.rayon_m,
        communes: zone.communes, sources: zone.sources.length ? zone.sources : [{ titre: "", url: "" }],
      }
    : {
        territoire_id: premier?.id ?? 0, type_code: "C4", niveau: "moyen", libelle: "", description: "",
        latitude: premier?.latitude ?? null, longitude: premier?.longitude ?? null, rayon_m: 2000, communes: [],
        sources: [{ titre: "", url: "" }],
      });
  const [cercle, setCercle] = useState(zone ? zone.rayon_m !== null : true);
  const [communes, setCommunes] = useState((zone?.communes ?? []).join(", "));
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const maj = <K extends keyof ZoneRisqueIn>(k: K, v: ZoneRisqueIn[K]) => setData((d) => ({ ...d, [k]: v }));
  const majSource = (i: number, s: Partial<SourceZone>) => maj("sources", data.sources.map((x, j) => (j === i ? { ...x, ...s } : x)));
  const territoire = territoires.find((x) => x.id === data.territoire_id);
  const centre: Coords | null = data.latitude !== null && data.longitude !== null ? [data.latitude, data.longitude] : null;
  const apercu: MapZone[] = cercle && centre && data.rayon_m
    ? [{ id: "apercu", pos: centre, radius: data.rayon_m, color: COULEUR_RISQUE[data.type_code] ?? "#64748b", label: data.libelle || t("zr.add"), solid: true }]
    : [];

  async function submit(e: FormEvent) {
    e.preventDefault();
    const payload: ZoneRisqueIn = {
      ...data,
      libelle: data.libelle.trim(),
      description: data.description.trim(),
      communes: communes.split(",").map((c) => c.trim()).filter(Boolean),
      sources: data.sources.filter((s) => s.titre.trim() || s.url.trim()),
      ...(cercle ? {} : { latitude: null, longitude: null, rayon_m: null }),
    };
    const champs = erreursZone(payload, cercle);
    if (champs.length) {
      setErreur(t("zr.invalid", { champs: champs.map((c) => t(`zr.f.${c}`)).join(", ") }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      if (zone) await zoneActions.modifier(zone.id, payload);
      else await zoneActions.creer(payload);
      notify(t("zr.saved"));
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Drawer
      title={zone ? `${t("zr.edit")} — ${zone.libelle}` : t("zr.add")}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          <button type="submit" form="zone-form" className={btn(space, "primary")} disabled={pending}>{pending ? t("s3.saving") : t("s3.save")}</button>
        </div>
      }
    >
      <form id="zone-form" className="pro-form" onSubmit={submit} noValidate>
        <Field label={t("zr.territory")}>
          <select className="pro-input" value={data.territoire_id} onChange={(e) => {
            const choisi = territoires.find((x) => x.id === Number(e.target.value));
            setData((d) => ({ ...d, territoire_id: Number(e.target.value), latitude: choisi?.latitude ?? d.latitude, longitude: choisi?.longitude ?? d.longitude }));
          }}>
            {territoires.map((x) => <option key={x.id} value={x.id}>{x.nom}{x.type === "wilaya" ? ` (${x.type})` : ""}</option>)}
          </select>
        </Field>
        <Field label={t("zr.type")}>
          <select className="pro-input" value={data.type_code} onChange={(e) => maj("type_code", e.target.value)}>
            {TYPES_RISQUE.map((c) => <option key={c} value={c}>{t(`zr.type.${c}`)}</option>)}
          </select>
        </Field>
        <Field label={t("zr.level")}>
          <select className="pro-input" value={data.niveau} onChange={(e) => maj("niveau", e.target.value as NiveauRisque)}>
            {NIVEAUX_RISQUE.map((n) => <option key={n} value={n}>{t(`zr.niveau.${n}`)}</option>)}
          </select>
        </Field>
        <Field label={t("zr.label")}>
          <input className="pro-input" required minLength={5} maxLength={120} value={data.libelle} onChange={(e) => maj("libelle", e.target.value)} />
        </Field>
        <Field label={t("zr.description")} wide>
          <TexteDictable rows={3} maxLength={1000} value={data.description} onChange={(v) => maj("description", v)} />
        </Field>
        <fieldset className="zr-emprise is-wide">
          <legend>{t("zr.extent")}</legend>
          <label><input type="radio" name="emprise" checked={cercle} onChange={() => setCercle(true)} /> {t("zr.extentCircle")}</label>
          <label><input type="radio" name="emprise" checked={!cercle} onChange={() => setCercle(false)} /> {t("zr.extentAll")}{territoire ? ` (${territoire.nom})` : ""}</label>
        </fieldset>
        {cercle && (
          <>
            <div className="is-wide">
              <p className="pro-sub">{t("zr.pickHint")}</p>
              <ProMap
                points={centre ? [{ id: "centre", pos: centre, color: COULEUR_RISQUE[data.type_code] ?? "#64748b", label: data.libelle || t("zr.add") }] : []}
                zones={apercu}
                height={240}
                center={centre ?? undefined}
                zoom={11}
                onPick={(pos) => setData((d) => ({ ...d, latitude: pos[0], longitude: pos[1] }))}
              />
            </div>
            <Field label={t("zr.lat")}>
              <input className="pro-input" type="number" step="0.0001" value={data.latitude ?? ""} onChange={(e) => maj("latitude", e.target.value === "" ? null : Number(e.target.value))} />
            </Field>
            <Field label={t("zr.lon")}>
              <input className="pro-input" type="number" step="0.0001" value={data.longitude ?? ""} onChange={(e) => maj("longitude", e.target.value === "" ? null : Number(e.target.value))} />
            </Field>
            <Field label={t("zr.radiusM")}>
              <input className={`pro-input${data.rayon_m !== null && (data.rayon_m < RAYON_MIN || data.rayon_m > RAYON_MAX) ? " is-invalid" : ""}`} type="number"
                min={RAYON_MIN} max={RAYON_MAX} step={100} value={data.rayon_m ?? ""}
                onChange={(e) => maj("rayon_m", e.target.value === "" ? null : Math.trunc(Number(e.target.value)))} />
            </Field>
          </>
        )}
        <Field label={t("zr.communes")} hint={t("zr.communesHint")} wide>
          <input className="pro-input" maxLength={600} value={communes} onChange={(e) => setCommunes(e.target.value)} />
        </Field>
        <fieldset className="zr-sources-edit is-wide">
          <legend>{t("zr.sources")}</legend>
          {data.sources.map((s, i) => (
            <div key={i} className="zr-source-row">
              <input className="pro-input" placeholder={t("zr.sourceTitle")} maxLength={200} value={s.titre} aria-label={t("zr.sourceTitle")}
                onChange={(e) => majSource(i, { titre: e.target.value })} />
              <input className="pro-input" placeholder={t("zr.sourceUrl")} maxLength={500} inputMode="url" value={s.url} aria-label={t("zr.sourceUrl")}
                onChange={(e) => majSource(i, { url: e.target.value })} />
              {data.sources.length > 1 && (
                <button type="button" className={btn(space, "soft", true)} aria-label={t("s3.remove")} onClick={() => maj("sources", data.sources.filter((_, j) => j !== i))}>×</button>
              )}
            </div>
          ))}
          {data.sources.length < 5 && (
            <button type="button" className={btn(space, "soft", true)} onClick={() => maj("sources", [...data.sources, { titre: "", url: "" }])}>+ {t("zr.addSource")}</button>
          )}
        </fieldset>
        {erreur && <p className="pro-banner tone-danger is-compact is-wide">{erreur}</p>}
      </form>
    </Drawer>
  );
}
