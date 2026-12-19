// Suite 7, tâche 51 : « Mon cachet et ma signature » dans le profil, pour le P/APC, le wali et leur représentant
// désigné, et (complément) le directeur du module 1 de la commune, qui signe le secrétariat du plan en dernier. Le serveur décide qui peut déposer (qualite), contrôle le format, la taille et ré-encode l'image.
import { useState, type ChangeEvent } from "react";
import { cachetActions, useMesImages, useMonImage } from "../../application/cachets";
import { redactionActions, usePlansOrsec } from "../../application/sprint3";
import { useI18n } from "../../application/i18n";
import { errorMessage } from "../../application/useAsync";
import { erreurFichierImage, SORTES_IMAGE, TYPES_IMAGE_ACCEPTES, type SorteImage } from "../../domain/cachets";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { useToast } from "./useToast";
import { Panel } from "./ui";
import "./cachets.css";
import { useConfirmer } from "./useConfirmer";

export function MonCachetSignature() {
  const { t } = useI18n();
  const { data } = useMesImages();
  if (!data?.qualite) return null;
  return (
    <Panel title={t("s7.cs.titre")}>
      <p className="pro-sub">{t("s7.cs.aide")}</p>
      {data.qualite === "representant" && <p className="pro-banner tone-info is-compact is-wide">{t("s7.cs.representant")}</p>}
      {data.qualite === "secretariat" && <p className="pro-banner tone-info is-compact is-wide">{t("s7.da.secretariat")}</p>}
      <div className="cachets-grille">
        {SORTES_IMAGE.map((sorte) => (
          <ImageProfil key={sorte} sorte={sorte} deposeLe={data[sorte]} />
        ))}
      </div>
      {data.qualite === "secretariat" && <PlansASigner pret={!!data.cachet && !!data.signature} />}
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

/** Complément de la tâche 51 : plans communaux visés par le wali qui attendent la signature du secrétariat. Le
 *  serveur décide (peut_viser_secretariat) et refait tous les contrôles. */
function PlansASigner({ pret }: { pret: boolean }) {
  const confirmer = useConfirmer();
  const { t } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const plans = usePlansOrsec();
  const [pending, setPending] = useState<number | null>(null);
  const aSigner = (plans.data ?? []).filter((p) => p.peut_viser_secretariat);

  async function signer(id: number) {
    if (!(await confirmer(t("s7.da.confirmer")))) return;
    setPending(id);
    try {
      await redactionActions.viserSecretariat(id);
      notify(t("s7.da.signe"));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(null);
    }
  }

  return (
    <section className="cachets-secretariat">
      <h3 className="cachets-case__titre">{t("s7.da.aSigner")}</h3>
      {aSigner.length === 0 ? (
        <p className="pro-sub">{t("s7.da.aucun")}</p>
      ) : (
        <ul className="pro-list is-wide">
          {aSigner.map((p) => (
            <li key={p.id}>
              <span>{p.libelle}</span>{" "}
              <button type="button" className={btn(space, "primary", true)} disabled={!pret || pending !== null}
                title={pret ? undefined : t("s7.da.manque")} onClick={() => void signer(p.id)}>
                {t("s7.da.signer")}
              </button>
            </li>
          ))}
        </ul>
      )}
      {!pret && aSigner.length > 0 && <p className="pro-banner tone-warning is-compact is-wide">{t("s7.da.manque")}</p>}
    </section>
  );
}
