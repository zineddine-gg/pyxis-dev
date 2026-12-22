// Suite 13, tâche 102 (décret 19-59, art. 48) : rapport d'un exercice terminé ou interrompu (déroulement, note, raison de
// l'arrêt), même si aucun plan n'a été déclenché.

import { useRapportExercice } from "../../application/exercices";
import { useI18n } from "../../application/i18n";
import { errorMessage } from "../../application/useAsync";
import { exercicesApi } from "../../data/exercicesApi";
import { dureeLisible } from "../../domain/redaction";
import { formatDate, formatDateTime } from "../format";
import { destinataireRapport } from "./destinataireRapport";
import { btn, useSpace } from "./space";
import { useToast } from "./useToast";
import { Badge, Dl, Drawer } from "./ui";

export function RapportExercicePopup({ exerciceId, onClose }: { exerciceId: number; onClose: () => void }) {
  const { t, tc, lang } = useI18n();
  const space = useSpace();
  const { fail } = useToast();
  const etat = useRapportExercice(exerciceId);
  const r = etat.data;
  const c = r?.contenu;
  const ar = lang === "ar";
  const quand = (par: string | null, le: string | null) => `${par ?? "—"} · ${le ? formatDateTime(le, lang) : "—"}`;

  return (
    <Drawer
      title={r ? `${t("s13.ex.rapport")} ${r.reference}` : t("s3.loading")}
      onClose={onClose}
      footer={r && (
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.close")}</button>
          <button type="button" className={btn(space, "primary")}
            onClick={() => exercicesApi.rapportPdf(r.exercice_id, r.reference).catch((err) => fail(errorMessage(err)))}>
            {t("s13.ex.pdf")}
          </button>
        </div>
      )}
    >
      {etat.error && <p className="pro-banner tone-danger is-compact">{etat.error}</p>}
      {r && c && (
        <div className="s3-rapport">
          {r.a_transmettre && (
            <p className="pro-banner tone-warning is-compact">{t("s13.ex.aTransmettreAide", { qui: destinataireRapport(t, tc, r) })}</p>
          )}
          <p className="pro-callout">
            <strong>{c.note ? t("s13.ex.note", { note: c.note.note }) : t("s13.ex.sansNote")}</strong>
            {c.note && (
              <>
                {" "}{t("s13.ex.noteDetail", { chaine: c.note.chaine ?? "—", modules: c.note.modules ?? "—", autorite: c.note.autorite ?? "—" })}{" "}
                {ar ? c.note.commentaire_ar || c.note.commentaire_fr : c.note.commentaire_fr}
              </>
            )}
          </p>
          <Dl items={[
            [t("s13.ex.pourquoi"), `${ar ? c.raison_ar : c.raison_fr}${c.precision_fin ? ` — ${c.precision_fin}` : ""}`],
            [t("s13.ex.type"), `${t(`zr.type.${c.type_code}`)} · ${tc(c.territoire)}`],
            [t("s13.ex.destinataire"), destinataireRapport(t, tc, r)],
            [t("s13.ex.prevu"), formatDate(c.date_prevue, lang)],
            [t("s13.ex.debut"), quand(c.lance_par, c.lance_le)],
            [t("s13.ex.fin"), quand(c.termine_par, c.termine_le)],
            [t("s13.ex.duree"), dureeLisible(c.duree_minutes, lang)],
            [t("s13.ex.signalements"), String(c.signalements)],
            [t("s13.ex.plans"), c.plans.length === 0 ? t("s13.ex.aucunPlan")
              : c.plans.map((p) => (p.rapport ? t("s13.ex.planRapport", { plan: p.reference, rapport: p.rapport }) : p.reference)).join(ar ? "، " : ", ")],
          ]} />
          <h3>{t("s13.ex.deroulement")}</h3>
          <ol className="s3-timeline">
            {c.deroulement.map((e, i) => (
              <li key={i}>
                <time>{e.date ? formatDateTime(e.date, lang) : "—"}</time>
                <span><strong>{ar ? e.titre_ar : e.titre_fr}</strong> — {e.acteur ?? t("s13.ex.plateforme")}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
    </Drawer>
  );
}

/** Étiquette de la fin de l'exercice (terminé, interrompu). */
export function FinExercice({ fin }: { fin: string }) {
  const { t } = useI18n();
  return <Badge tone={fin === "interrompue" ? "warning" : "success"}>{t(fin === "interrompue" ? "s13.ex.interrompu" : "s13.ex.termine")}</Badge>;
}
