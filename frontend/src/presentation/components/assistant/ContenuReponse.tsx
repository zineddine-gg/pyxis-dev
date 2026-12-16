// Suite 6, tâche 39 : contenu d'un message de l'assistant. Réponse des données : blocs (ReponseBase) ; réponse des
// documents : le texte habituel (passé par la page). Toujours la source. Dans l'historique, une réponse des données
// est gardée sans numéro de téléphone (loi 18-07) : « Afficher à nouveau » relit les données avec les droits du
// moment, sans rien enregistrer.
import { useState, type ReactNode } from "react";
import { useI18n } from "../../../application/i18n";
import { reafficherReponse, type OrigineReponse, type ReponseComplete } from "../../../data/assistantBaseApi";
import ReponseBase from "./ReponseBase";
import SourceReponse from "./SourceReponse";

type Props = {
  origine?: OrigineReponse;
  complet?: ReponseComplete;
  messageId?: number | null;
  choixFermes: boolean;
  choixPris?: string | null;
  onChoisir: (id: string, libelle: string) => void;
  /** Le texte habituel de la page (réponse des documents, ou réponse des données relue de l'historique). */
  texte: ReactNode;
};

export default function ContenuReponse({ origine = "documents", complet, messageId, choixFermes, choixPris, onChoisir, texte }: Props) {
  const { t, lang } = useI18n();
  const [relue, setRelue] = useState<ReponseComplete | null>(null);
  const [erreur, setErreur] = useState(false);
  const [enCours, setEnCours] = useState(false);
  const affichee = relue ?? (complet && complet.blocs.length > 0 ? complet : null);

  async function reafficher() {
    if (!messageId) return;
    setEnCours(true);
    setErreur(false);
    try {
      setRelue(await reafficherReponse(messageId, lang === "ar" ? "ar" : "fr"));
    } catch {
      setErreur(true);
    } finally {
      setEnCours(false);
    }
  }

  return (
    <>
      {affichee ? (
        <ReponseBase reponse={affichee} choixFermes={choixFermes || !!relue} choixPris={choixPris} onChoisir={onChoisir} />
      ) : (
        texte
      )}
      {origine === "base" && !affichee && messageId && (
        <button type="button" className="rb-action rb-reafficher" onClick={() => void reafficher()} disabled={enCours}>
          {t("s6.reafficher")}
        </button>
      )}
      {erreur && (
        <p className="rb-dictee-message" role="alert">
          {t("s6.reafficher.erreur")}
        </p>
      )}
      <SourceReponse
        origine={origine}
        sourceDonnees={affichee?.source_donnees ?? null}
        exercice={affichee?.exercice ?? complet?.exercice ?? false}
      />
    </>
  );
}
