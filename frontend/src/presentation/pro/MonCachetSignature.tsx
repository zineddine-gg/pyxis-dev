// Suite 7, tâche 51 : « Mon cachet et ma signature » dans le profil, pour le P/APC, le wali et leur représentant
// désigné. Le serveur décide qui peut déposer (qualite), contrôle le format, la taille et ré-encode l'image.
import { useState, type ChangeEvent } from "react";
import { cachetActions, useMesImages, useMonImage } from "../../application/cachets";
import { useI18n } from "../../application/i18n";
import { errorMessage } from "../../application/useAsync";
import { erreurFichierImage, SORTES_IMAGE, TYPES_IMAGE_ACCEPTES, type SorteImage } from "../../domain/cachets";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { useToast } from "./useToast";
import { Panel } from "./ui";
import "./cachets.css";

export function MonCachetSignature() {
  const { t } = useI18n();
  const { data } = useMesImages();
  if (!data?.qualite) return null;
  return (
    <Panel title={t("s7.cs.titre")}>
      <p className="pro-sub">{t("s7.cs.aide")}</p>
      {data.qualite === "representant" && <p className="pro-banner tone-info is-compact is-wide">{t("s7.cs.representant")}</p>}
      <div className="cachets-grille">
        {SORTES_IMAGE.map((sorte) => (
          <ImageProfil key={sorte} sorte={sorte} deposeLe={data[sorte]} />
        ))}
      </div>
    </Panel>
  );
}

function ImageProfil({ sorte, deposeLe }: { sorte: SorteImage; deposeLe: string | null }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const url = useMonImage(sorte, deposeLe);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function choisir(e: ChangeEvent<HTMLInputElement>) {
    const fichier = e.target.files?.[0];
    e.target.value = "";
    if (!fichier) return;
    const cle = erreurFichierImage(fichier);
    if (cle) {
      setErreur(t(cle));
      return;
    }
    setErreur(null);
    setPending(true);
    try {
      await cachetActions.deposer(sorte, fichier);
      notify(t("s7.cs.depose"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  async function retirer() {
    setPending(true);
    setErreur(null);
    try {
      await cachetActions.retirer(sorte);
      notify(t("s7.cs.retire"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="cachets-case">
      <h3 className="cachets-case__titre">{t(`s7.cs.${sorte}`)}</h3>
      <div className="cachets-case__image">
        {url ? <img src={url} alt={t(`s7.cs.${sorte}`)} /> : <span className="pro-sub">{t("s7.cs.aucune")}</span>}
      </div>
      {deposeLe && <p className="pro-sub">{t("s7.cs.deposeLe", { date: formatDateTime(deposeLe, lang) })}</p>}
      <div className="s3-actions">
        <label className={btn(space, deposeLe ? "soft" : "primary")} aria-disabled={pending}>
          {pending ? t("s7.cs.envoi") : deposeLe ? t("s7.cs.remplacer") : t("s7.cs.choisir")}
          <input type="file" accept={TYPES_IMAGE_ACCEPTES.join(",")} hidden disabled={pending} onChange={(e) => void choisir(e)} />
        </label>
        {deposeLe && (
          <button type="button" className={btn(space, "danger")} disabled={pending} onClick={() => void retirer()}>
            {t("s7.cs.retirer")}
          </button>
        )}
      </div>
      {erreur && <p className="pro-banner tone-danger is-compact is-wide">{erreur}</p>}
    </div>
  );
}
