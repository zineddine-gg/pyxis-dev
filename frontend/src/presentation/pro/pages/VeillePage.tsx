// L6 (EQ02-455) : cellule de veille de la wilaya (décret 19-59, art. 21).
// - La cellule émet un bulletin : type de risque, niveau, source, communes et zones à risque citées, durée, tout en
//   puces (listes du serveur) ; précision en choix rapides et dictée. Le serveur prévient le wali, le président de
//   l'APC des communes citées, le secrétaire général et la Protection civile (PCO et PCF du module 1).
// - Correction du 11/12 : le bulletin PEUT mettre sous surveillance des zones citées qui étaient à l'état normal
//   (cases « Mettre sous surveillance ») ; la Protection civile lève ensuite la surveillance (écran « Zones
//   surveillées »). Les trois niveaux du bulletin sont un choix de l'application, pas ceux de la loi.
//   Lien avec la mise en alerte (L3) : à brancher quand L3 sera fusionnée.
// - Les autorités, le SG et la Protection civile lisent les bulletins qui concernent leur territoire.

import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { useBulletins, useChoixVeille, veilleActions } from "../../../application/exercices";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { errorMessage } from "../../../application/useAsync";
import { can, roleDeCrise } from "../../../domain/auth";
import {
  MOTIFS_LEVEE_VEILLE,
  NIVEAUX_VEILLE,
  PRECISION_AUTRE_MIN,
  PRECISION_MAX,
  SOURCES_VEILLE,
  type Bulletin,
  type EtatBulletin,
  type MotifLeveeVeille,
  type NiveauVeille,
  type SourceVeille,
} from "../../../domain/exercices";
import { TYPES_RISQUE } from "../../../domain/risques";
import PhrasesRapides from "../../components/PhrasesRapides";
import TexteDictable from "../../components/TexteDictable";
import { formatDateTime } from "../../format";
import { AlertesAutoriteConsole } from "../alertesAutorite";
import { menuFor } from "../menu";
import { btn, useSpace } from "../space";
import { ErreurChargement } from "../suiviPlan";
import { useToast } from "../useToast";
import { Badge, Chips, Empty, Field, PageHead, Panel, type Tone } from "../ui";
import "../renforts.css";

const TON_NIVEAU: Record<NiveauVeille, Tone> = { vigilance: "info", vigilance_renforcee: "warning", danger: "danger" };
// Suite 10 (lot C, P2) : l'état reste sobre ; la couleur forte est réservée au niveau du bulletin (un « Danger » en cours
// ne doit pas paraître vert).
const TON_ETAT: Record<EtatBulletin, Tone> = { a_venir: "neutral", en_cours: "info", expiree: "neutral", levee: "neutral" };

export default function VeillePage() {
  const { t } = useI18n();
  const { user } = useAuth();
  const cellule = can(user, "veille:emettre");
  const [filtre, setFiltre] = useState<"en_cours" | "tous">("en_cours");
  const bulletins = useBulletins(filtre === "en_cours");
  const [ouvert, setOuvert] = useState(false);
  // Allègement du 17/12 : la cellule de veille parle au wali et au président de l'APC, qui parlent ensuite au module 4
  // (bouton « Informer la population ») et peuvent mettre leur territoire en alerte (L3) sans plan déclenché.
  const autorite = !!user && can(user, "plan:declencher");
  const informe = !!user && autorite && menuFor(user).some((i) => i.path === "communication");

  return (
    <div className="rc-page">
      <PageHead
        title={t("bv.title")}
        lead={t(cellule ? "bv.leadCellule" : "bv.lead")}
        leadPlus={<p>{t("bv.leadPlus")}</p>}
        actions={
          informe ? (
            <Link className="rc-btn rc-btn--soft" to="/pro/communication">
              {t("ep.veille.informer")}
            </Link>
          ) : undefined
        }
      />
      {cellule && (
        <Panel>
          <details className="pro-plus" open={ouvert} onToggle={(e) => setOuvert((e.currentTarget as HTMLDetailsElement).open)}>
            <summary>{t("bv.new")}</summary>
            {ouvert && <Emettre onDone={() => setOuvert(false)} />}
          </details>
        </Panel>
      )}
      <Chips<"en_cours" | "tous">
        label={t("bv.filter")}
        value={filtre}
        onChange={setFiltre}
        options={[{ value: "en_cours", label: t("bv.filtre.en_cours") }, { value: "tous", label: t("bv.filtre.tous") }]}
      />
      {bulletins.error && <ErreurChargement message={bulletins.error} onReload={bulletins.reload} />}
      {!bulletins.data && !bulletins.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {bulletins.data?.length === 0 && <Empty>{t(`bv.empty.${filtre}`)}</Empty>}
      {bulletins.data && bulletins.data.length > 0 && (
        <ul className="op-list">
          {bulletins.data.map((b) => (
            <li key={b.id}>
              <LigneBulletin b={b} levable={cellule && (b.etat === "en_cours" || b.etat === "a_venir")} />
            </li>
          ))}
        </ul>
      )}
      {/* L3 : mise en alerte du territoire sans plan (wali, président de l'APC) ; le ministre voit les alertes. */}
      {autorite && user && <AlertesAutoriteConsole peutMettre={["president_apc", "wali"].includes(roleDeCrise(user))} />}
    </div>
  );
}

/** Puces à choix multiple (communes, zones) : un clic coche, un second décoche. */
function Multi({ options, value, onChange, label }: {
  options: { id: number; label: string }[];
  value: number[];
  onChange: (ids: number[]) => void;
  label: string;
}) {
  return (
    <div className="renfort-suggestions" role="group" aria-label={label}>
      {options.map((o) => {
        const pris = value.includes(o.id);
        return (
          <button key={o.id} type="button" className={pris ? "is-active" : ""} aria-pressed={pris}
            onClick={() => onChange(pris ? value.filter((v) => v !== o.id) : [...value, o.id])}>
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

function Emettre({ onDone }: { onDone: () => void }) {
  const { t, tc } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const choix = useChoixVeille(true);
  const [type, setType] = useState("");
  const [niveau, setNiveau] = useState<NiveauVeille | "">("");
  const [source, setSource] = useState<SourceVeille | "">("");
  const [communes, setCommunes] = useState<number[]>([]);
  const [zones, setZones] = useState<number[]>([]);
  const [surveiller, setSurveiller] = useState<number[]>([]);
  const [duree, setDuree] = useState("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  if (choix.error) return <ErreurChargement message={choix.error} onReload={choix.reload} />;
  if (!choix.data) return <p className="pro-sub">{t("s3.loading")}</p>;
  const c = choix.data;
  // Zones proposées : celles des communes cochées, ou toute la wilaya si aucune commune n'est cochée.
  const zonesProposees = c.zones.filter((z) => (communes.length === 0 || communes.includes(z.territoire_id)) && (!type || z.type_code === type));
  const citees = zones.filter((id) => zonesProposees.some((z) => z.id === id));
  // Mise sous surveillance : seulement des zones citées, à l'état normal (le serveur ignore les autres).
  const surveillables = zonesProposees.filter((z) => citees.includes(z.id) && z.etat_surveillance === "normale");

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!type || !niveau || !source || !duree) {
      setErreur(t("bv.missing"));
      return;
    }
    if (source === "autre" && precision.trim().length < PRECISION_AUTRE_MIN) {
      setErreur(t("bv.precisionRequired", { min: PRECISION_AUTRE_MIN }));
      return;
    }
    setPending(true);
    setErreur(null);
    try {
      await veilleActions.emettre({
        type_code: type, niveau, source, precision: precision.trim(), commune_ids: communes,
        zone_ids: citees, zones_surveillance: surveiller.filter((id) => surveillables.some((z) => z.id === id)),
        duree_heures: Number(duree),
      });
      notify(t("bv.ok"));
      onDone();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form" onSubmit={submit} noValidate>
      <Field label={t("bv.type")} wide>
        <Chips<string> label={t("bv.type")} value={type} onChange={setType}
          options={TYPES_RISQUE.map((code) => ({ value: code, label: t(`zr.type.${code}`) }))} />
      </Field>
      <Field label={t("bv.niveau")} hint={t("bv.niveauHint")} wide>
        <Chips<NiveauVeille | ""> label={t("bv.niveau")} value={niveau} onChange={setNiveau}
          options={NIVEAUX_VEILLE.map((n) => ({ value: n, label: t(`bv.niveau.${n}`) }))} />
      </Field>
      <Field label={t("bv.source")} wide>
        <Chips<SourceVeille | ""> label={t("bv.source")} value={source} onChange={setSource}
          options={SOURCES_VEILLE.map((s) => ({ value: s, label: t(`bv.source.${s}`) }))} />
      </Field>
      <Field label={t("bv.communes")} hint={t("bv.communesHint", { wilaya: tc(c.wilaya.nom) })} wide>
        <Multi label={t("bv.communes")} value={communes} onChange={setCommunes}
          options={c.communes.map((x) => ({ id: x.id, label: tc(x.nom) }))} />
      </Field>
      {zonesProposees.length > 0 && (
        <Field label={t("bv.zones")} hint={t("bv.zonesHint")} wide>
          <Multi label={t("bv.zones")} value={zones} onChange={setZones}
            options={zonesProposees.map((z) => ({ id: z.id, label: z.libelle }))} />
        </Field>
      )}
      {surveillables.length > 0 && (
        <Field label={t("bv.surveiller")} hint={t("bv.surveillerHint")} wide>
          <Multi label={t("bv.surveiller")} value={surveiller} onChange={setSurveiller}
            options={surveillables.map((z) => ({ id: z.id, label: z.libelle }))} />
        </Field>
      )}
      <Field label={t("bv.duree")} wide>
        <Chips<string> label={t("bv.duree")} value={duree} onChange={setDuree}
          options={c.durees_heures.map((h) => ({ value: String(h), label: t("bv.heures", { n: h }) }))} />
      </Field>
      <Field label={t("bv.precision")} wide>
        <PhrasesRapides groupe="bulletinVeille" value={precision} onChange={setPrecision} maxLength={PRECISION_MAX} />
        <TexteDictable rows={2} maxLength={PRECISION_MAX} value={precision} onChange={setPrecision} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "primary")} disabled={pending || !type || !niveau || !source || !duree}>
          {pending ? t("bv.doing") : t("bv.do")}
        </button>
      </div>
    </form>
  );
}

function LigneBulletin({ b, levable }: { b: Bulletin; levable: boolean }) {
  const { t, tc, lang } = useI18n();
  const space = useSpace();
  const [levee, setLevee] = useState(false);
  const date = (iso: string) => formatDateTime(iso, lang);
  return (
    <div className="pro-callout">
      <p>
        <strong>{t(`zr.type.${b.type_code}`)}</strong> · {tc(b.wilaya_nom)}{" "}
        <Badge tone={TON_NIVEAU[b.niveau]}>{t(`bv.niveau.${b.niveau}`)}</Badge>{" "}
        <Badge tone={TON_ETAT[b.etat]}>{t(`bv.etat.${b.etat}`)}</Badge>
      </p>
      <p className="pro-sub">
        {t("bv.period", { debut: date(b.debut), fin: date(b.fin) })} · {t(`bv.source.${b.source}`)}
        {b.precision && ` — ${b.precision}`}
      </p>
      <p className="pro-sub">{b.commune_ids.length === 0 ? t("bv.toute") : t("bv.nCommunes", { n: b.commune_ids.length })}</p>
      {b.zones.length > 0 && (
        <p className="pro-sub">
          {t("bv.zonesCitees")} {b.zones.map((z) => z.libelle).join(", ")} · <Link to="/pro/zones-surveillees">{t("bv.voirZones")}</Link>
        </p>
      )}
      {b.zones_surveillance.length > 0 && (
        <p className="pro-sub">
          {t("bv.misesSurveillance")} {b.zones.filter((z) => b.zones_surveillance.includes(z.id)).map((z) => z.libelle).join(", ")}
        </p>
      )}
      {b.motif_levee && <p className="pro-sub">{t("bv.leveePar", { nom: b.leve_par ?? "", motif: t(`bv.levee.${b.motif_levee}`) })}</p>}
      {levable && !levee && (
        <div className="pro-form__actions">
          <button type="button" className={btn(space, "soft", true)} onClick={() => setLevee(true)}>{t("bv.lever")}</button>
        </div>
      )}
      {levee && <Lever b={b} onDone={() => setLevee(false)} />}
    </div>
  );
}

function Lever({ b, onDone }: { b: Bulletin; onDone: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [motif, setMotif] = useState<MotifLeveeVeille | "">("");
  const [precision, setPrecision] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!motif) return;
    if (motif === "autre" && precision.trim().length < PRECISION_AUTRE_MIN) {
      setErreur(t("bv.precisionRequired", { min: PRECISION_AUTRE_MIN }));
      return;
    }
    setPending(true);
    try {
      await veilleActions.lever(b.id, motif, precision.trim());
      notify(t("bv.leveeOk"));
      onDone();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="pro-form" onSubmit={submit} noValidate>
      <Field label={t("bv.motifLevee")} wide>
        <Chips<MotifLeveeVeille | ""> label={t("bv.motifLevee")} value={motif} onChange={setMotif}
          options={MOTIFS_LEVEE_VEILLE.map((m) => ({ value: m, label: t(`bv.levee.${m}`) }))} />
      </Field>
      <Field label={t("bv.precision")} wide>
        <PhrasesRapides groupe="leveeVeille" value={precision} onChange={setPrecision} maxLength={PRECISION_MAX} />
        <TexteDictable rows={2} maxLength={PRECISION_MAX} value={precision} onChange={setPrecision} />
      </Field>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide" role="alert">{erreur}</p>}
      <div className="pro-form__actions">
        <button type="submit" className={btn(space, "primary")} disabled={pending || !motif}>{t("bv.leverDo")}</button>
      </div>
    </form>
  );
}
