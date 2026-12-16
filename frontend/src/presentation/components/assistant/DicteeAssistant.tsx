// Suite 6, tâche 39 : dictée de la question (français ou arabe, reconnus par le serveur, modèle local). Le micro
// enregistre au plus la durée permise par le serveur ; le texte reconnu remplace la question, que l'on peut relire
// avant d'envoyer. Sans réseau ou sans moteur de dictée : un message clair, la saisie au clavier reste possible.
import { useEffect, useRef, useState } from "react";
import { useI18n } from "../../../application/i18n";
import { useEtatDictee } from "../../../application/sprint3";
import { errorMessage } from "../../../application/useAsync";
import { assembler, microDisponible, ouvrirMicro, type Enregistreur, type MorceauDicte } from "../../../data/micro";
import { dicteeApi } from "../../../data/sprint3Api";

type Etat = "repos" | "ecoute" | "transcription";

export default function DicteeAssistant({ onTexte, desactive }: { onTexte: (texte: string) => void; desactive?: boolean }) {
  const { t } = useI18n();
  const etatServeur = useEtatDictee();
  const [etat, setEtat] = useState<Etat>("repos");
  const [message, setMessage] = useState<string | null>(null);
  const [enLigne, setEnLigne] = useState(() => (typeof navigator === "undefined" ? true : navigator.onLine));
  const enregistreur = useRef<Enregistreur | null>(null);
  const morceaux = useRef<MorceauDicte[]>([]);
  const minuteur = useRef<number | null>(null);

  useEffect(() => {
    const maj = () => setEnLigne(navigator.onLine);
    window.addEventListener("online", maj);
    window.addEventListener("offline", maj);
    return () => {
      window.removeEventListener("online", maj);
      window.removeEventListener("offline", maj);
      enregistreur.current?.annuler();
      if (minuteur.current !== null) window.clearTimeout(minuteur.current);
    };
  }, []);

  const disponible = !!etatServeur.data?.disponible && microDisponible();
  const dureeMax = etatServeur.data?.duree_max_secondes ?? 60;

  async function transcrire() {
    if (minuteur.current !== null) window.clearTimeout(minuteur.current);
    minuteur.current = null;
    enregistreur.current?.terminer();
    enregistreur.current = null;
    const liste = morceaux.current;
    morceaux.current = [];
    if (liste.length === 0) {
      setEtat("repos");
      return;
    }
    setEtat("transcription");
    try {
      const { wav, duree } = assembler(liste);
      const res = await dicteeApi.transcrire(wav, duree, "auto");
      if (res.texte.trim()) onTexte(res.texte.trim());
      setMessage(null);
    } catch (err) {
      setMessage(errorMessage(err));
    } finally {
      setEtat("repos");
    }
  }

  async function commencer() {
    setMessage(null);
    if (!navigator.onLine) {
      setMessage(t("s6.dictee.horsLigne"));
      return;
    }
    try {
      morceaux.current = [];
      enregistreur.current = await ouvrirMicro((m) => morceaux.current.push(m));
      setEtat("ecoute");
      minuteur.current = window.setTimeout(() => void transcrire(), dureeMax * 1000);
    } catch {
      setMessage(t("s6.dictee.refus"));
    }
  }

  if (!enLigne) {
    return (
      <p className="rb-dictee-message" role="status">
        {t("s6.dictee.horsLigne")}
      </p>
    );
  }
  if (!disponible) return null;
  return (
    <div className="rb-dictee">
      <button
        type="button"
        className={`rb-dictee-btn${etat === "ecoute" ? " is-ecoute" : ""}`}
        disabled={desactive || etat === "transcription"}
        aria-pressed={etat === "ecoute"}
        onClick={() => (etat === "ecoute" ? void transcrire() : void commencer())}
      >
        <span aria-hidden="true">🎤</span>{" "}
        {etat === "ecoute" ? t("s6.dictee.arreter") : etat === "transcription" ? t("s6.dictee.transcription") : t("s6.dictee")}
      </button>
      {etat === "ecoute" && (
        <span className="rb-dictee-etat" role="status">
          {t("s6.dictee.ecoute")}
        </span>
      )}
      {message && (
        <span className="rb-dictee-message" role="alert">
          {message}
        </span>
      )}
    </div>
  );
}
