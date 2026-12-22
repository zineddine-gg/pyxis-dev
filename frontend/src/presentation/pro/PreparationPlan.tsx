// Suite 13, tâche 100 (décret 19-59, art. 9) : ce qui doit être prêt avant de soumettre le plan. Le secrétaire général
// voit ce qui manque et le complète ici ; l'autorité relit la même chose avant d'approuver. Les contrôles eux-mêmes sont
// faits par le serveur (CC-13, CC-14, CC-15).

import { useState } from "react";
import { Link } from "react-router";
import { useI18n } from "../../application/i18n";
import { preparationActions, usePreparation } from "../../application/sprint3";
import { errorMessage } from "../../application/useAsync";
import { redactionApi } from "../../data/sprint3Api";
import type { PlanOrsec } from "../../domain/redaction";
import PhrasesRapides from "../components/PhrasesRapides";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { useConfirmer } from "./useConfirmer";
import { useToast } from "./useToast";
import { Badge, Field, Panel } from "./ui";

export default function PreparationPlan({ plan }: { plan: PlanOrsec }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const confirmer = useConfirmer();
  const { notify, fail } = useToast();
  const etat = usePreparation(plan.id);
  // Texte en cours de saisie ; null : celui du serveur.
  const [brouillon, setBrouillon] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const p = etat.data;
  if (etat.error) return <p className="pro-banner tone-danger is-compact">{etat.error}</p>;
  if (!p) return null;

  const texte = brouillon ?? p.synthese ?? "";
  const synthesePrete = !!p.synthese || !!p.piece;
  const histoPret = p.evenements > 0 || !!p.aucune_catastrophe_le;
  const etatDe = (pret: boolean) => (
    <Badge tone={pret ? "success" : "warning"}>{t(pret ? "s13.prep.pret" : "s13.prep.manque")}</Badge>
  );

  async function faire(action: () => Promise<unknown>, message: string): Promise<boolean> {
    setPending(true);
    try {
      await action();
      notify(message);
      return true;
    } catch (err) {
      fail(errorMessage(err));
      return false;
    } finally {
      setPending(false);
    }
  }

  async function declarer(declare: boolean) {
    if (declare && !(await confirmer(t("s13.prep.declarerConfirmer")))) return;
    await faire(() => preparationActions.declarer(plan.id, declare),
      t(declare ? "s13.prep.declarationFaite" : "s13.prep.declarationRetiree"));
  }

  async function enregistrer() {
    const propre = texte.trim();
    if (propre && p && propre.length < p.synthese_min) {
      fail(t("s13.prep.syntheseCourte", { min: p.synthese_min }));
      return;
    }
    if (await faire(() => preparationActions.synthese(plan.id, propre || null), t("s13.prep.syntheseEnregistree"))) {
      setBrouillon(null);
    }
  }

  return (
    <Panel title={t("s13.prep.titre")}>
      <p className="pro-sub">{t("s13.prep.aide")}</p>

      <div className="pro-callout">
        <strong>{t("s13.prep.zones")}</strong> {etatDe(p.zones > 0)}
        <p>{p.zones > 0 ? t("s13.prep.zonesNb", { n: p.zones }) : t("s13.prep.zonesAucune")}</p>
        {p.peut_modifier && <p><Link className="pro-link" to="/pro/zones-risque">{t("s13.prep.zonesOuvrir")}</Link></p>}
      </div>

      <div className="pro-callout">
        <strong>{t("s13.prep.histo")}</strong> {etatDe(histoPret)}
        <p>
          {p.evenements > 0 ? t("s13.prep.histoNb", { n: p.evenements })
            : p.aucune_catastrophe_le ? t("s13.prep.declare", { date: formatDateTime(p.aucune_catastrophe_le, lang) })
            : t("s13.prep.histoVide")}
        </p>
        {p.peut_modifier && (
          <div className="s3-actions">
            <Link className={btn(space, "soft", true)} to={`/pro/consultation?plan=${plan.id}&fiche=01`}>{t("s13.prep.histoOuvrir")}</Link>
            {p.aucune_catastrophe_le ? (
              <button type="button" className={btn(space, "soft", true)} disabled={pending} onClick={() => void declarer(false)}>
                {t("s13.prep.retirerDeclaration")}
              </button>
            ) : p.evenements === 0 && (
              <button type="button" className={btn(space, "soft", true)} disabled={pending} onClick={() => void declarer(true)}>
                {t("s13.prep.declarer")}
              </button>
            )}
          </div>
        )}
      </div>

      <div className="pro-callout">
        <strong>{t("s13.prep.synthese")}</strong> {etatDe(synthesePrete)}
        {p.peut_modifier ? (
          <div className="pro-form">
            <Field label={t("s13.prep.synthese")} hint={t("s13.prep.syntheseAide", { min: p.synthese_min })} wide>
              <PhrasesRapides groupe="syntheseRisques" value={texte} onChange={setBrouillon} maxLength={p.synthese_max} />
              <TexteDictable rows={8} maxLength={p.synthese_max} value={texte} onChange={setBrouillon} />
            </Field>
            <div className="s3-actions is-wide">
              <button type="button" className={btn(space, "primary")} disabled={pending || brouillon === null || texte.trim() === (p.synthese ?? "")}
                onClick={() => void enregistrer()}>
                {t("s13.prep.syntheseEnregistrer")}
              </button>
            </div>
            <Field label={t("s13.prep.piece")} wide>
              <input className="pro-input" type="file" accept="application/pdf,image/jpeg,image/png" disabled={pending}
                onChange={(e) => {
                  const fichier = e.target.files?.[0];
                  e.target.value = ""; // le même fichier peut être choisi de nouveau après une erreur
                  if (fichier) void faire(() => preparationActions.joindre(plan.id, fichier), t("s13.prep.pieceJointe"));
                }} />
            </Field>
          </div>
        ) : p.synthese ? (
          <p dir="auto" style={{ whiteSpace: "pre-line" }}>{p.synthese}</p>
        ) : !p.piece && <p>{t("s13.prep.syntheseAbsente")}</p>}
        {p.piece && (
          <div className="s3-actions">
            <button type="button" className={btn(space, "soft", true)}
              onClick={() => redactionApi.pieceSynthese(plan).catch((e) => fail(errorMessage(e)))}>
              {t("s13.prep.pieceOuvrir")}
            </button>
            {p.peut_modifier && (
              <button type="button" className={btn(space, "soft", true)} disabled={pending}
                onClick={() => void faire(() => preparationActions.retirerPiece(plan.id), t("s13.prep.pieceRetiree"))}>
                {t("s13.prep.pieceRetirer")}
              </button>
            )}
          </div>
        )}
      </div>
    </Panel>
  );
}
