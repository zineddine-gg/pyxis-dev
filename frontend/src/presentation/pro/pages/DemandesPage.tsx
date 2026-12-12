// Autorités : demandes de déclenchement (situation hors de contrôle, demande du niveau inférieur). Accepter déclenche le plan ; refuser exige un motif (RG-O08).

import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useI18n } from "../../../application/i18n";
import { planActions, useDemandes } from "../../../application/orsec";
import { useOptionsDeclenchement } from "../../../application/evacuations";
import { evacuationAuDeclenchement, type EvacuationIn } from "../../../domain/evacuation";
import { FormulaireEvacuation } from "../evacuations";
import PhrasesRapides from "../../components/PhrasesRapides";
import TexteDictable from "../../components/TexteDictable";
import { ETATS_DEMANDE, NIVEAUX, type Demande, type GravitePlan } from "../../../domain/orsec";
import { ChoixGravite } from "../gravite";
import TexteTraduisible from "../../components/TexteTraduisible";
import { formatDateTime } from "../../format";
import { ReasonDialog } from "../dialogs";
import { useToast } from "../useToast";
import { Badge, Chips, Empty, PageHead, type Tone } from "../ui";

type Filtre = "a_traiter" | "toutes";

const ORIGINE_TONE: Record<Demande["origine"], Tone> = {
  hors_controle: "danger",
  demande_apc: "warning",
  demande_wali: "warning",
  proposition_auto: "info",
};

export default function DemandesPage() {
  const [params] = useSearchParams();
  const [filtre, setFiltre] = useState<Filtre>("a_traiter");
  const demandes = useDemandes();
  const focus = Number(params.get("id")) || null;
  const aTraiter = demandes.data?.filter((d) => d.peut_traiter) ?? [];
  const rows = filtre === "a_traiter" ? aTraiter : demandes.data ?? [];

  return (
    <div className="rc-page">
      <PageHead
        title="Demandes de déclenchement"
        lead="Accepter déclenche le plan, refuser exige un motif."
        leadPlus="Vous êtes saisi quand un module déclare la situation hors de contrôle, ou quand l'autorité du niveau inférieur vous demande le plan de votre niveau. Sans réponse, la demande est relancée."
      />
      <div className="rc-toolbar">
        <Chips<Filtre>
          label="Filtrer"
          value={filtre}
          onChange={setFiltre}
          options={[
            { value: "a_traiter", label: "À traiter", count: aTraiter.length },
            { value: "toutes", label: "Toutes", count: demandes.data?.length },
          ]}
        />
      </div>
      {demandes.error && <p className="pro-banner tone-danger is-compact">{demandes.error}</p>}
      {demandes.data && rows.length === 0 && <Empty>{filtre === "a_traiter" ? "Aucune demande en attente de votre décision." : "Aucune demande."}</Empty>}
      <ul className="orsec-cards">
        {rows.map((d) => (
          <DemandeCard key={d.id} demande={d} focused={d.id === focus} />
        ))}
      </ul>
    </div>
  );
}

function DemandeCard({ demande: d, focused }: { demande: Demande; focused: boolean }) {
  const { lang } = useI18n();
  const navigate = useNavigate();
  const { notify } = useToast();
  const [dialog, setDialog] = useState<"accepter" | "refuser" | null>(null);
  // L1 : gravité du plan déclenché ; vide : « critique » si le signalement d'origine l'est, sinon « normale ».
  const [gravite, setGravite] = useState<GravitePlan | "">("");
  const scrollIfFocused = (el: HTMLLIElement | null) => {
    if (focused && el) el.scrollIntoView({ block: "center" });
  };
  const titre = `Plan ${NIVEAUX[d.niveau]} — ${d.territoire.nom}${d.type ? ` · ${d.type.libelle}` : ""}`;
  const auteurDate = `${d.auteur ? `Par ${d.auteur}` : "Ancienne proposition de la plateforme"} · ${formatDateTime(d.cree_le, lang)}`;

  // Demande déjà traitée : une seule ligne (référence, territoire, état), le détail s'ouvre au clic.
  if (d.etat !== "en_attente" && !d.peut_traiter) {
    return (
      <li className="orsec-card is-done" ref={scrollIfFocused}>
        <details className="pro-plus" open={focused || undefined}>
          <summary>
            {d.reference}
            {d.exercice && " · exercice"} · {titre} · {ETATS_DEMANDE[d.etat]}
          </summary>
          <p className="orsec-card__meta">
            <Badge tone={ORIGINE_TONE[d.origine]}>{d.origine_libelle}</Badge>
          </p>
          <p className="orsec-card__desc">{d.motif}</p>
          <p className="orsec-card__meta">
            {auteurDate}
            {d.relances > 0 && ` · relancée ${d.relances} fois`}
            {d.traitee_par && ` · traitée par ${d.traitee_par}`}
          </p>
          {d.motif_refus && <p className="pro-sub">Motif du refus : {d.motif_refus}</p>}
        </details>
      </li>
    );
  }

  const enAttenteChezMoi = d.etat === "en_attente" && d.peut_traiter;
  // L3 (correction du 11/12) : pour C1, C2, C4, C5, C6, C9, accepter la demande demande aussi la zone d'évacuation,
  // comme le déclenchement direct (pas au niveau national, comme au déclenchement direct).
  const avecEvacuation = evacuationAuDeclenchement(d.type?.code ?? "") && d.niveau !== "national";

  return (
    <li
      className={`orsec-card${d.etat === "en_attente" ? " is-urgent" : " is-done"}`}
      ref={scrollIfFocused}
    >
      <div className="orsec-card__head">
        <span className="op-row__ref">
          {d.reference}
          {d.exercice && " · exercice"}
        </span>
        <span className="op-inline">
          <Badge tone={ORIGINE_TONE[d.origine]}>{d.origine_libelle}</Badge>
          {!enAttenteChezMoi && (
            <Badge tone={d.etat === "en_attente" ? "warning" : d.etat === "acceptee" ? "success" : "neutral"}>{ETATS_DEMANDE[d.etat]}</Badge>
          )}
        </span>
      </div>
      <h3 className="orsec-card__title">{titre}</h3>
      <TexteTraduisible className="orsec-card__desc" texte={d.motif} />
      <p className="orsec-card__meta">
        {auteurDate}
        {d.relances > 0 && ` · relancée ${d.relances} fois`}
      </p>
      {(d.traitee_par || d.motif_refus) && (
        <details className="pro-plus">
          <summary>Plus de détails</summary>
          {d.traitee_par && <p className="orsec-card__meta">Traitée par {d.traitee_par}</p>}
          {d.motif_refus && <p className="pro-sub">Motif du refus : {d.motif_refus}</p>}
        </details>
      )}
      {d.peut_traiter && <ChoixGravite value={gravite} onChange={setGravite} auto />}
      {d.peut_traiter && (
        <div className="orsec-card__actions">
          <button type="button" className="rc-btn rc-btn--primary" onClick={() => setDialog("accepter")}>
            Accepter et déclencher le plan
          </button>
          <button type="button" className="rc-btn rc-btn--soft" onClick={() => setDialog("refuser")}>
            Refuser
          </button>
        </div>
      )}
      {dialog === "accepter" && avecEvacuation && (
        <AccepterAvecEvacuation demande={d} gravite={gravite || undefined} onClose={() => setDialog(null)} />
      )}
      {dialog === "accepter" && !avecEvacuation && (
        <ReasonDialog
          title={`Déclencher le plan ${NIVEAUX[d.niveau]} — ${d.territoire.nom}`}
          label="Motif du déclenchement"
          phrases="declenchement"
          hint="Facultatif : le motif de la demande est repris s'il est vide. Les modules sont mobilisés, les voisins et le niveau supérieur passent en alerte."
          confirmLabel="Déclencher"
          optional
          danger
          onConfirm={async (motif) => {
            const { plan } = await planActions.traiterDemande(d.id, true, motif, gravite || undefined);
            notify(`${plan?.libelle ?? "Plan"} déclenché.`);
            if (plan) navigate(`/pro/plans?id=${plan.id}`);
          }}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === "refuser" && (
        <ReasonDialog
          title={`Refuser la demande ${d.reference}`}
          label="Motif du refus"
          phrases="refusDemande"
          hint="Obligatoire : il est transmis à l'auteur de la demande."
          confirmLabel="Refuser la demande"
          onConfirm={async (motif) => {
            await planActions.traiterDemande(d.id, false, motif);
            notify(`Demande ${d.reference} refusée.`);
          }}
          onClose={() => setDialog(null)}
        />
      )}
    </li>
  );
}

/** L3 : accepter une demande pour un type « à évacuer » : motif facultatif, puis zone d'évacuation ; le bouton du
 * formulaire accepte la demande, déclenche le plan et décide l'évacuation (choix de l'application). */
function AccepterAvecEvacuation({ demande: d, gravite, onClose }: { demande: Demande; gravite?: GravitePlan; onClose: () => void }) {
  const { t } = useI18n();
  const navigate = useNavigate();
  const [motif, setMotif] = useState("");
  const options = useOptionsDeclenchement(d.type?.code ?? "", true);

  async function accepter(evacuation: EvacuationIn): Promise<string> {
    if (!window.confirm(`${t("l3.dem.confirm", { r: d.reference })} ${t("l3.trig.confirmEvacuation")}`)) {
      throw new Error(t("l3.trig.annule"));
    }
    const { plan } = await planActions.traiterDemande(d.id, true, motif.trim(), gravite, evacuation);
    if (plan) navigate(`/pro/plans?id=${plan.id}`);
    return `${t("l3.trig.ok", { p: plan?.libelle ?? "" })} ${t("l3.trig.okEvacuation")}`;
  }

  return (
    <div className="pro-form">
      <p className="pro-callout tone-warning is-wide">{t("l3.dem.lead")}</p>
      <label className="is-wide">
        <span>{t("l3.dem.motif")}</span>
        <PhrasesRapides groupe="declenchement" value={motif} onChange={setMotif} maxLength={1000} />
        <TexteDictable rows={2} maxLength={1000} value={motif} onChange={setMotif} />
      </label>
      {options.error && <p className="pro-banner tone-danger is-compact is-wide">{options.error}</p>}
      {options.data && (
        <FormulaireEvacuation
          listes={options.data}
          niveau={d.niveau}
          titre={t("l3.trig.evacuationTitle")}
          libelleEnvoi={t("l3.dem.submit")}
          enAttente={t("l3.trig.pending")}
          onEnvoyer={accepter}
          onDone={onClose}
        />
      )}
      <div className="rc-actions is-wide">
        <button type="button" className="rc-btn rc-btn--ghost" onClick={onClose}>
          {t("l3.dem.annuler")}
        </button>
      </div>
    </div>
  );
}
