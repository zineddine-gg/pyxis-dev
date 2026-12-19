// Suite 9, tâche 65 : le PCF et le PCO d'un module lisent la note de leur module dans chaque exercice terminé de leur
// territoire (le serveur filtre : jamais la note des autres modules ni la note globale). La note est calculée par
// des règles ; chaque point perdu est expliqué.

import { useMesNotesExercice } from "../../../application/exercices";
import { useI18n } from "../../../application/i18n";
import { formatDate } from "../../format";
import { NoteModuleVue } from "../bilanExercice";
import { ErreurChargement } from "../suiviPlan";
import { Empty, PageHead } from "../ui";

export default function NotesExercicePage() {
  const { t, tc, lang } = useI18n();
  const notes = useMesNotesExercice();
  return (
    <div className="rc-page">
      <PageHead title={t("ne.pageTitre")} lead={t("ne.pageLead")} />
      {notes.error && <ErreurChargement message={notes.error} onReload={notes.reload} />}
      {!notes.data && !notes.error && <p className="pro-sub">{t("s3.loading")}</p>}
      {notes.data?.length === 0 && <Empty>{t("ne.pageVide")}</Empty>}
      {notes.data && notes.data.length > 0 && (
        <ul className="op-list">
          {notes.data.map((n) => (
            <li key={`${n.exercice_id}-${n.module}`}>
              <p>
                <strong>{t("ne.exerciceDu", { type: tc(n.type_libelle), territoire: tc(n.territoire),
                  date: formatDate(n.date_prevue, lang) })}</strong>
              </p>
              <NoteModuleVue m={n.detail} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
