// Évacuations (OC-12 C2, D28) : écran commun à la Protection civile, à l'autorité du plan et aux modules prévenus.
// 1. les évacuations en cours (ou toutes) des plans du territoire du compte, avec leur carte ;
// 2. le détail (?evacuation=, lien des notifications) : carte de la zone, motif, consignes, modules prévenus et leurs
//    accusés de réception, étapes ; décision, refus, levée (autorité), retrait (PCO qui l'a proposée), accusé de
//    réception (modules prévenus) ;
// 3. pour le PCO de la Protection civile et l'autorité : « Proposer » ou « Décider » une évacuation sur un plan
//    déclenché de leur territoire (le même formulaire est dans l'onglet « Évacuations » du suivi du plan).
// 4. en tête, pour l'autorité et la Protection civile : le contrôle des évacuations par l'IA (IA3).
// Choix de l'application : aucun texte ne dit qui décide une évacuation (OC-12, point à confirmer n° 3).

import { useState } from "react";
import { useSearchParams } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { useEvacuations, useOptionsEvacuation } from "../../../application/evacuations";
import { useI18n } from "../../../application/i18n";
import { usePlansActifs } from "../../../application/orsec";
import { peutSaisir, voitAnomaliesIA } from "../../../domain/evacuation";
import { ControleIaEvacuations } from "../controleIaEvacuations";
import { CarteEvacuations, EvacuationDrawer, EvacuationForm, ListeEvacuations } from "../evacuations";
import { btn, useSpace } from "../space";
import { ErreurChargement } from "../suiviPlan";
import { Chips, Empty, PageHead } from "../ui";
import "../suivi.css";
import { ConseilsIA } from "../ConseilsIA";

type Filtre = "en_cours" | "toutes";

export default function EvacuationsPage() {
  const { t } = useI18n();
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [filtre, setFiltre] = useState<Filtre>("en_cours");
  const evacuations = useEvacuations(filtre === "en_cours");
  const id = Number(params.get("evacuation")) || null;
  const liste = evacuations.data ?? [];
  const ouvrir = (n: number) => setParams({ evacuation: String(n) });

  return (
    <div className="rc-page">
      <PageHead title={t("ev.title")} lead={t("ev.lead")} leadPlus={<p>{t("ev.leadPlus")}</p>} />
      {voitAnomaliesIA(user) && <ControleIaEvacuations />}
      {user && peutSaisir(user, { actif: true }) && <NouvelleEvacuation />}
      <Chips<Filtre>
        label={t("ev.filter")}
        value={filtre}
        onChange={setFiltre}
        options={(["en_cours", "toutes"] as Filtre[]).map((f) => ({ value: f, label: t(`ev.filtre.${f}`) }))}
      />
      {evacuations.error && <ErreurChargement message={evacuations.error} onReload={evacuations.reload} />}
      {!evacuations.data && !evacuations.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {evacuations.data && liste.length === 0 && <Empty>{t(`ev.empty.${filtre}`)}</Empty>}
      <CarteEvacuations evacuations={liste} onOpen={ouvrir} />
      {liste.length > 0 && <ListeEvacuations evacuations={liste} onOpen={ouvrir} />}
      {id && <EvacuationDrawer key={id} id={id} onClose={() => setParams({})} />}
    </div>
  );
}

/** PCO de la Protection civile ou autorité : choix du plan déclenché, puis formulaire. Seuls les plans où le compte
 *  peut agir sont proposés (le wali ne décide pas sur un plan communal) ; le serveur vérifie toujours. */
function NouvelleEvacuation() {
  const { t } = useI18n();
  const { user } = useAuth();
  const space = useSpace();
  const plans = usePlansActifs();
  const [ouvert, setOuvert] = useState(false);
  const [planId, setPlanId] = useState<number | null>(null);
  const actifs = (plans.data ?? []).filter((p) => peutSaisir(user, p));
  const choisi = planId ?? (actifs.length === 1 ? actifs[0].id : null);
  const options = useOptionsEvacuation(choisi ?? 0, ouvert && choisi !== null);

  if (actifs.length === 0) return null;
  if (!ouvert) {
    return (
      <div className="s3-actions">
        <button type="button" className={btn(space, "primary")} onClick={() => setOuvert(true)}>
          {t("ev.new")}
        </button>
      </div>
    );
  }
  return (
    <section className="pro-callout" aria-label={t("ev.new")}>
      {actifs.length > 1 && (
        <Chips<string>
          label={t("ev.newOnPlan")}
          value={choisi ? String(choisi) : ""}
          onChange={(v) => setPlanId(Number(v))}
          options={actifs.map((p) => ({ value: String(p.id), label: `${p.libelle} · ${p.type.libelle}` }))}
        />
      )}
      {options.error && <p className="pro-banner tone-danger is-compact" role="alert">{options.error}</p>}
      {/* Suite 6, tâche 44 : conseils de l'IA sur l'évacuation (la décision reste à l'autorité). */}
      {choisi && (
        <ConseilsIA key={`cia-${choisi}`} planId={choisi} exercice={actifs.find((p) => p.id === choisi)?.exercice ?? false} cas={["evacuation"]} />
      )}
      {choisi && options.data && (
        <EvacuationForm
          key={choisi}
          planId={choisi}
          options={options.data}
          onDone={() => {
            setOuvert(false);
            setPlanId(null);
          }}
        />
      )}
      <div className="s3-actions">
        <button type="button" className={btn(space, "soft")} onClick={() => setOuvert(false)}>
          {t("common.cancel")}
        </button>
      </div>
    </section>
  );
}
