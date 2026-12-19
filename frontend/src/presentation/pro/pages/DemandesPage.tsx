// Autorités : demandes de déclenchement (situation hors de contrôle, demande du niveau inférieur). Accepter déclenche le plan ; refuser exige un motif (RG-O08).

import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useI18n } from "../../../application/i18n";
import { libellePlan, nomType, ouDefaut } from "../../../application/libelles";
import { planActions, useDemandes } from "../../../application/orsec";
import { useOptionsDeclenchement } from "../../../application/evacuations";
import { evacuationAuDeclenchement } from "../../../domain/evacuation";
import { FenetreDecision } from "../fenetreDecision";
import { type Demande } from "../../../domain/orsec";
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
  const { t } = useI18n();
  const [params] = useSearchParams();
  const [filtre, setFiltre] = useState<Filtre>("a_traiter");
  const demandes = useDemandes();
  const focus = Number(params.get("id")) || null;
  const aTraiter = demandes.data?.filter((d) => d.peut_traiter) ?? [];
  const rows = filtre === "a_traiter" ? aTraiter : demandes.data ?? [];

  return (
    <div className="rc-page">
      <PageHead
        title={t("dem.titre")}
        lead={t("dem.lead")}
        leadPlus={t("dem.leadPlus")}
      />
      <div className="rc-toolbar">
        <Chips<Filtre>
          label={t("dem.filtrer")}
          value={filtre}
          onChange={setFiltre}
          options={[
            { value: "a_traiter", label: t("dem.aTraiter"), count: aTraiter.length },
            { value: "toutes", label: t("dem.toutes"), count: demandes.data?.length },
          ]}
        />
      </div>
      {demandes.error && <p className="pro-banner tone-danger is-compact">{demandes.error}</p>}
      {demandes.data && rows.length === 0 && <Empty>{t(filtre === "a_traiter" ? "dem.aucuneAttente" : "dem.aucune")}</Empty>}
      <ul className="orsec-cards">
        {rows.map((d) => (
          <DemandeCard key={d.id} demande={d} focused={d.id === focus} />
        ))}
      </ul>
    </div>
  );
}

function DemandeCard({ demande: d, focused }: { demande: Demande; focused: boolean }) {
  const { t, lang } = useI18n();
  const { notify } = useToast();
  const [dialog, setDialog] = useState<"accepter" | "refuser" | null>(null);
  const scrollIfFocused = (el: HTMLLIElement | null) => {
    if (focused && el) el.scrollIntoView({ block: "center" });
  };
  const niveau = t(`dom.niveau.${d.niveau}`);
  const titre = `${t("dem.titrePlan", { niveau, territoire: d.territoire.nom })}${d.type ? ` · ${nomType(t, lang, d.type.code, d.type.libelle)}` : ""}`;
  const auteurDate = `${d.auteur ? t("dem.par", { nom: d.auteur }) : t("dem.ancienneProposition")} · ${formatDateTime(d.cree_le, lang)}`;
  const origine = ouDefaut(t, `dom.origine.${d.origine}`, d.origine_libelle);

  // Demande déjà traitée : une seule ligne (référence, territoire, état), le détail s'ouvre au clic.
  if (d.etat !== "en_attente" && !d.peut_traiter) {
    return (
      <li className="orsec-card is-done" ref={scrollIfFocused}>
        <details className="pro-plus" open={focused || undefined}>
          <summary>
            {d.reference}
            {d.exercice && t("tsit.exercice")} · {titre} · {t(`dom.etatDemande.${d.etat}`)}
          </summary>
          <p className="orsec-card__meta">
            <Badge tone={ORIGINE_TONE[d.origine]}>{origine}</Badge>
          </p>
          <p className="orsec-card__desc">{d.motif}</p>
          <p className="orsec-card__meta">
            {auteurDate}
            {d.relances > 0 && t("dem.relancee", { n: d.relances })}
            {d.traitee_par && t("dem.traiteePar", { nom: d.traitee_par })}
          </p>
          {d.motif_refus && <p className="pro-sub">{t("dem.motifRefus", { m: d.motif_refus })}</p>}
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
          {d.exercice && t("tsit.exercice")}
        </span>
        <span className="op-inline">
          <Badge tone={ORIGINE_TONE[d.origine]}>{origine}</Badge>
          {!enAttenteChezMoi && (
            <Badge tone={d.etat === "en_attente" ? "warning" : d.etat === "acceptee" ? "success" : "neutral"}>{t(`dom.etatDemande.${d.etat}`)}</Badge>
          )}
        </span>
      </div>
      <h3 className="orsec-card__title">{titre}</h3>
      <TexteTraduisible className="orsec-card__desc" texte={d.motif} />
      <p className="orsec-card__meta">
        {auteurDate}
        {d.relances > 0 && t("dem.relancee", { n: d.relances })}
      </p>
      {(d.traitee_par || d.motif_refus) && (
        <details className="pro-plus">
          <summary>{t("pc.plusDetails")}</summary>
          {d.traitee_par && <p className="orsec-card__meta">{t("dem.traiteeParSeul", { nom: d.traitee_par })}</p>}
          {d.motif_refus && <p className="pro-sub">{t("dem.motifRefus", { m: d.motif_refus })}</p>}
        </details>
      )}
      {d.peut_traiter && (
        <div className="orsec-card__actions">
          <button type="button" className="rc-btn rc-btn--primary" onClick={() => setDialog("accepter")}>
            {t("dem.accepter")}
          </button>
          <button type="button" className="rc-btn rc-btn--soft" onClick={() => setDialog("refuser")}>
            {t("dem.refuser")}
          </button>
        </div>
      )}
      {/* Suite 11, tâche 84 : un seul « Accepter » ; il ouvre la fenêtre en étapes (gravité et motif, zone si le type
          l'exige, modules prévenus et récapitulatif), avec un seul bouton « Déclencher le plan » à la fin. */}
      {dialog === "accepter" && <AccepterDemande demande={d} avecEvacuation={avecEvacuation} onClose={() => setDialog(null)} />}
      {dialog === "refuser" && (
        <ReasonDialog
          title={t("dem.refuserTitre", { ref: d.reference })}
          label={t("dem.motifRefusLabel")}
          phrases="refusDemande"
          hint={t("dem.refusHint")}
          confirmLabel={t("dem.refuserDemande")}
          onConfirm={async (motif) => {
            await planActions.traiterDemande(d.id, false, motif);
            notify(t("dem.refusee", { ref: d.reference }));
          }}
          onClose={() => setDialog(null)}
        />
      )}
    </li>
  );
}

/** Suite 11, tâche 84 : accepter une demande dans la fenêtre en étapes. ① gravité (aucune choisie d'avance) et motif
 * (celui de la demande s'il reste vide) ; ② zone d'évacuation pour C1, C2, C4, C5, C6, C9 (proposée par l'IA ou les
 * règles, coupée en exercice) ; ③ modules mobilisés (lecture seule) et récapitulatif. Le bouton déclenche le plan et,
 * s'il y a lieu, décide l'évacuation. */
function AccepterDemande({ demande: d, avecEvacuation, onClose }: { demande: Demande; avecEvacuation: boolean; onClose: () => void }) {
  const { t, lang } = useI18n();
  const navigate = useNavigate();
  const options = useOptionsDeclenchement(d.type?.code ?? "", true);
  const niveau = t(`dom.niveau.${d.niveau}`);

  return (
    <FenetreDecision
      titre={t("s11.fd.titreDemande", { ref: d.reference })}
      onClose={onClose}
      listes={options.data ?? null}
      listesErreur={options.error}
      niveau={d.niveau}
      exercice={!!d.exercice}
      // Suite 10, tâche 70 : l'IA (ou les règles) propose la zone ; coupée pendant un exercice (lot 1).
      source={d.exercice ? null : { demande: d.id }}
      declenchement={{
        typeLibelle: d.type ? nomType(t, lang, d.type.code, d.type.libelle) : "—",
        territoire: `${niveau} · ${d.territoire.nom}`,
        motifDemande: d.motif,
      }}
      avecEvacuation={avecEvacuation}
      onEnvoyer={async ({ gravite, motif, evacuation }) => {
        const { plan } = await planActions.traiterDemande(d.id, true, motif, gravite, evacuation);
        if (plan) navigate(`/pro/plans?id=${plan.id}`);
        const message = t("s11.fd.okDeclenche", { p: plan ? libellePlan(t, lang, plan) : t("pc.plan") });
        return evacuation ? `${message} ${t("s11.fd.okEvacuation")}` : message;
      }}
    />
  );
}
