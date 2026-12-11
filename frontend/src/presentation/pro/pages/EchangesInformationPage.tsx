// Information de la population (D16) : le président de l'APC (plan communal) ou le wali (plan de wilaya) dit au PCF du
// module 4 « Communication et information » de son territoire quelles informations donner à la population, et le PCF
// lui répond (avant le sprint 6 : le secrétaire général, dont les anciens messages restent affichés). Écran léger : le
// fil (le plus récent en bas), puis le champ de saisie (dictée possible) et, s'il y a un plan actif sur le territoire,
// le choix facultatif du plan concerné. Les droits sont vérifiés par le serveur.

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Navigate } from "react-router";
import { useAuth } from "../../../application/auth/useAuth";
import { echangeActions, useConversationEchange } from "../../../application/echanges";
import { useI18n } from "../../../application/i18n";
import { errorMessage } from "../../../application/useAsync";
import { coteAutorite, type CoteEchange, type MessageEchange, type ParticipantEchange } from "../../../domain/echanges";
import PhrasesRapides from "../../components/PhrasesRapides";
import TexteDictable from "../../components/TexteDictable";
import TexteTraduisible from "../../components/TexteTraduisible";
import { ACCESS_DENIED_PATH } from "../../../config";
import { formatDateTime } from "../../format";
import { titreAutoriteEchange } from "../autorite";
import { menuFor } from "../menu";
import { btn, useSpace } from "../space";
import { useToast } from "../useToast";
import { Badge, Empty, PageHead, Panel } from "../ui";
import "./echanges.css";

/** Réservé au président de l'APC, au wali et au PCF du module 4 : un PCF d'un autre module (ou un secrétaire général)
 *  qui tape l'adresse est renvoyé vers « accès refusé » (le serveur refuse de toute façon, 403). */
export default function EchangesInformationPage() {
  const { user } = useAuth();
  if (user && !menuFor(user).some((item) => item.path === "communication")) {
    return <Navigate to={ACCESS_DENIED_PATH} replace />;
  }
  return <ConversationInformation />;
}

function ConversationInformation() {
  const i18n = useI18n();
  const { t, tc, lang } = i18n;
  const space = useSpace();
  const { notify } = useToast();
  const conv = useConversationEchange();
  const data = conv.data;
  // Messages plus anciens chargés à la demande (gardés quand le fil se recharge).
  const [anciens, setAnciens] = useState<MessageEchange[]>([]);
  const [plusAnciens, setPlusAnciens] = useState<boolean | null>(null);
  const [texte, setTexte] = useState("");
  const [planId, setPlanId] = useState<number | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const fil = useRef<HTMLDivElement>(null);
  const dernier = useRef<number | null>(null);

  const recents = data?.messages ?? [];
  const premierRecent = recents[0]?.id ?? Infinity;
  const messages = [...anciens.filter((m) => m.id < premierRecent), ...recents];
  const resteAnciens = plusAnciens ?? data?.a_plus ?? false;
  const cote: CoteEchange = data?.cote ?? "apc";
  const niveau = data?.territoire_type ?? "commune";
  // Clé des textes : l'autorité (« apc », « wali ») ou le PCF selon le niveau de son interlocuteur (« pcf.commune »).
  const cle = cote === "pcf" ? `pcf.${niveau}` : cote;
  const max = data?.texte_max ?? 2000;
  const longueur = texte.trim().length;
  // Un plan levé entre-temps n'est plus proposé.
  const planChoisi = data?.plans_actifs.some((p) => p.id === planId) ? planId : null;
  // « la commune de El Kseur » dans la langue de l'écran (un seul territoire par conversation).
  const nomLieu = data?.territoire_nom ? tc(data.territoire_nom) : "";
  const lieu = data ? (nomLieu ? t(`ech.lieu.${data.territoire_type}`, { nom: nomLieu }) : data.territoire) : "";
  /** Titre officiel traduit : « Président de l'APC de … », « Wali de la wilaya de … », « Secrétaire général de … »
   *  (anciens messages) ou l'autorité du module 4 (référentiel) ; sinon le nom. */
  const titreDe = (p: ParticipantEchange, c: CoteEchange) => {
    if (c !== "pcf") return nomLieu ? titreAutoriteEchange(i18n, c, niveau, nomLieu) : p.titre ?? p.nom;
    return p.titre ? tc(p.titre) : p.nom;
  };
  /** Le nom du compte à côté du titre, sauf s'il le répète déjà (comptes de démonstration). */
  const nomEnPlus = (p: ParticipantEchange, c: CoteEchange) => {
    if (c === "pcf") return p.titre && !p.nom.startsWith(p.titre) ? p.nom : null;
    return c !== "sg" && !p.nom.startsWith(p.role) ? p.nom : null;
  };
  const autre: CoteEchange = cote === "pcf" ? coteAutorite(niveau) : "pcf";

  // Ouvrir l'écran vaut lecture : les messages reçus sont marqués lus (et leurs notifications).
  const nonLus = data?.non_lus ?? 0;
  useEffect(() => {
    if (nonLus > 0) void echangeActions.marquerLus().catch(() => undefined);
  }, [nonLus]);

  // Le plus récent en bas : on descend au bas du fil quand un nouveau message arrive.
  const idDernier = recents[recents.length - 1]?.id ?? null;
  useEffect(() => {
    if (idDernier !== null && idDernier !== dernier.current && fil.current) {
      fil.current.scrollTop = fil.current.scrollHeight;
    }
    dernier.current = idDernier;
  }, [idDernier]);

  async function chargerAnciens() {
    const avant = messages[0]?.id;
    if (!avant) return;
    try {
      const page = await echangeActions.plusAnciens(avant);
      setAnciens((liste) => [...page.messages, ...liste]);
      setPlusAnciens(page.a_plus);
    } catch (err) {
      setErreur(errorMessage(err));
    }
  }

  async function envoyer(e: FormEvent) {
    e.preventDefault();
    setErreur(null);
    if (!longueur) return setErreur(t("ech.empty.text"));
    if (longueur > max) return setErreur(t("ech.tooLong", { max }));
    setPending(true);
    try {
      await echangeActions.envoyer(texte, planChoisi);
      setTexte("");
      notify(t("ech.sent.toast"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="rc-page">
      <PageHead title={t(`ech.title.${cle}`)} lead={t(`ech.lead.${cle}`)} leadPlus={<p>{t("ech.plus")}</p>} />
      {conv.error && <p className="pro-banner tone-danger is-compact">{conv.error}</p>}
      {data && (
        <>
          {data.peut_ecrire ? (
            <p className="pro-sub">
              {t("ech.with")}{" "}
              {data.interlocuteurs.map((p, i) => (
                <span key={p.id} title={p.nom}>
                  {i > 0 && ", "}
                  <strong>{titreDe(p, autre)}</strong>
                  {nomEnPlus(p, autre) && ` (${nomEnPlus(p, autre)})`}
                </span>
              ))}
              {/* Le titre du président de l'APC ou du wali nomme déjà le territoire : on ne le répète pas. */}
              {autre === "pcf" && ` · ${lieu}`}
            </p>
          ) : (
            <p className="pro-banner tone-warning is-compact">{t(`ech.none.${cle}`, { lieu })}</p>
          )}

          <Panel flush>
            <div className="ech-fil" ref={fil} aria-live="polite">
              {resteAnciens && (
                <button type="button" className={`${btn(space, "soft", true)} ech-fil__plus`} onClick={() => void chargerAnciens()}>
                  {t("ech.older")}
                </button>
              )}
              {messages.length === 0 && <Empty>{t(`ech.empty.${cle}`)}</Empty>}
              {messages.map((m) => (
                <article key={m.id} className={`ech-msg${m.de_moi ? " is-mine" : ""}`}>
                  <header className="ech-msg__head">
                    <strong title={m.auteur.nom}>{m.de_moi ? t("ech.you") : titreDe(m.auteur, m.cote)}</strong>
                    <span>{formatDateTime(m.cree_le, lang)}</span>
                    {/* Ancien message du secrétaire général (avant le sprint 6) : lisible, il n'écrit plus. */}
                    {m.cote === "sg" && <Badge tone="neutral">{t("ech.ancien")}</Badge>}
                    {m.plan_reference && <Badge tone="info">{m.plan_reference}</Badge>}
                  </header>
                  <TexteTraduisible as="div" className="ech-msg__texte" texte={m.texte} />
                  {m.de_moi && <span className="ech-msg__etat">{m.lu_le ? t("ech.read") : t("ech.sent")}</span>}
                </article>
              ))}
            </div>
          </Panel>

          {data.peut_ecrire && (
            <Panel>
              <form className="ech-form" onSubmit={envoyer}>
                <label className="ech-form__label" htmlFor="ech-texte">{t(`ech.write.${cle}`)}</label>
                <PhrasesRapides groupe={cote === "pcf" ? "echangePcf" : "echangeAutorite"} value={texte} onChange={setTexte} maxLength={max} />
                <TexteDictable
                  id="ech-texte"
                  rows={3}
                  maxLength={max}
                  value={texte}
                  onChange={setTexte}
                  placeholder={t(`ech.placeholder.${cle}`)}
                />
                <div className="ech-form__bar">
                  {data.plans_actifs.length > 0 && (
                    <select
                      className="pro-input ech-form__plan"
                      aria-label={t("ech.plan")}
                      value={planChoisi ?? ""}
                      onChange={(e) => setPlanId(e.target.value ? Number(e.target.value) : null)}
                    >
                      <option value="">{t("ech.plan")}</option>
                      {data.plans_actifs.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.reference} · {p.type_libelle}{p.exercice ? ` (${t("s3.exercise")})` : ""}
                        </option>
                      ))}
                    </select>
                  )}
                  <span className={`ech-form__compte${longueur > max ? " is-over" : ""}`}>{t("ech.count", { n: longueur, max })}</span>
                  <button type="submit" className={btn(space, "primary")} disabled={pending || !longueur}>
                    {pending ? t("ech.sending") : t("ech.send")}
                  </button>
                </div>
              </form>
            </Panel>
          )}
          {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
        </>
      )}
    </div>
  );
}
