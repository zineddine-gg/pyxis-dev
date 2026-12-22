// Comptes rendus des modules : au passage d'un plan en relèvement, le PCF de chaque module engagé dans
// l'intervention rédige le compte rendu de cette phase, et celui de chaque module mobilisé pour le relèvement
// rédige, au fil de la phase, celui du relèvement (actions, ressources humaines et moyens matériels engagés,
// bilan, difficultés). Tous les champs se dictent. Le plan ne se lève qu'une fois tous ces comptes rendus remis ; avec
// le rapport de levée, ils forment le rapport général.
// Pour alléger l'écran : les comptes rendus à rédiger d'abord, les remis dans un bloc replié.

import { useState } from "react";
import { useSearchParams } from "react-router";
import { useI18n } from "../../../application/i18n";
import { useAuth } from "../../../application/auth/useAuth";
import { compteRenduActions, useComptesRendus } from "../../../application/sprint3";
import { errorMessage } from "../../../application/useAsync";
import { comptesRendusApi } from "../../../data/sprint3Api";
import { CHAMPS_COMPTE_RENDU, type ChampCompteRendu, type CompteRendu } from "../../../domain/redaction";
import TexteDictable from "../../components/TexteDictable";
import TexteTraduisible from "../../components/TexteTraduisible";
import { formatDateTime } from "../../format";
import { lignePcf } from "../autorite";
import { SuiviReleveMesures } from "../releve";
import { btn, useSpace } from "../space";
import { useToast } from "../useToast";
import { Badge, Drawer, Empty, Field, PageHead, Panel } from "../ui";

/** Champs toujours ouverts ; les autres se replient (ouverts d'office s'ils sont déjà remplis). */
const CHAMPS_PRINCIPAUX: ChampCompteRendu[] = ["actions", "bilan"];

/** `planId` (espace du plan, 17/12) : seulement les comptes rendus de ce plan. */
export default function ComptesRendusPage({ planId }: { planId?: number } = {}) {
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const comptes = useComptesRendus();
  const [ouvert, setOuvert] = useState<number | null>(Number(params.get("id")) || null);
  // Un clic sur une notification change ?id= sans remonter la page : on ouvre le compte rendu demandé.
  const demande = Number(params.get("id")) || null;
  const [demandeVue, setDemandeVue] = useState(demande);
  if (demande !== demandeVue) {
    setDemandeVue(demande);
    if (demande) setOuvert(demande);
  }
  // Fermer retire le numéro de l'adresse : la même notification rouvre alors son compte rendu.
  const fermer = () => {
    setOuvert(null);
    if (!params.has("id")) return;
    const reste = new URLSearchParams(params);
    reste.delete("id");
    setParams(reste, { replace: true });
  };
  const rows = (comptes.data ?? []).filter((c) => planId === undefined || c.plan_id === planId);
  const courant = rows.find((c) => c.id === ouvert) ?? null;
  const aRediger = rows.filter((c) => c.etat !== "remis");
  const remis = rows.filter((c) => c.etat === "remis");
  // Le PCF ne voit que son module : la colonne « Module » n'apparaît que si plusieurs modules sont listés.
  const plusieursModules = new Set(rows.map((c) => c.module_numero)).size > 1;
  // Suite 7, tâche 54 : le PCF voit en haut les mesures du relèvement de son module, pour chaque plan en cours (le
  // bloc ne montre rien hors du relèvement). Un plan par compte rendu ; son module est celui de ses comptes rendus.
  const { user } = useAuth();
  const plansEnCours =
    user?.role_code === "directeur_module"
      ? [...new Map(rows.filter((c) => c.plan_actif).map((c) => [c.plan_id, c] as const)).values()]
      : [];

  return (
    <div className="rc-page">
      <PageHead title={t("s3.cr.title")} lead={t("s3.cr.leadShort")} />
      {plansEnCours.map((c) => (
        <SuiviReleveMesures
          key={c.plan_id}
          planId={c.plan_id}
          module={c.module_numero}
          enHaut
          titrePlan={plansEnCours.length > 1 ? c.plan : undefined}
        />
      ))}
      <details className="pro-plus">
        <summary>{t("ux3.moreDetails")}</summary>
        <p className="pro-sub">{t("s3.cr.lead")}</p>
      </details>
      {comptes.error && <p className="pro-banner tone-danger is-compact">{comptes.error}</p>}
      {comptes.data && rows.length === 0 && <Empty>{t("s3.cr.empty")}</Empty>}
      {aRediger.length > 0 && (
        <Panel title={`${t("s3.cr.state.a_rediger")} (${aRediger.length})`} flush>
          <TableComptes rows={aRediger} module={plusieursModules} remis={false} onOpen={setOuvert} />
        </Panel>
      )}
      {remis.length > 0 && (
        // Ouvert d'office quand il ne reste rien à rédiger.
        <details className="pro-plus" open={aRediger.length === 0}>
          <summary>{t("s3.cr.state.remis")} ({remis.length})</summary>
          <Panel flush>
            <TableComptes rows={remis} module={plusieursModules} remis onOpen={setOuvert} />
          </Panel>
        </details>
      )}
      {courant && <CompteRenduPopup key={courant.id} compte={courant} onClose={fermer} />}
    </div>
  );
}

function TableComptes({
  rows, module, remis, onOpen,
}: { rows: CompteRendu[]; module: boolean; remis: boolean; onOpen: (id: number) => void }) {
  const { t, lang, tc } = useI18n();
  const space = useSpace();
  return (
    <div className="rc-table-wrap">
      <table className="rc-table">
        <thead>
          <tr>
            <th>{t("s3.rap.plan")}</th><th>{t("s3.cr.phase")}</th>
            {module && <th>{t("s3.rap.module")}</th>}
            <th>{t("s3.red.state")}</th>
            {remis && <th>{t("s3.rap.date")}</th>}
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((c) => (
            <tr key={c.id}>
              <td><strong>{c.rapport ?? c.plan_reference}</strong> · {c.plan}</td>
              <td>{phaseLibelle(t, c)}</td>
              {module && <td>M{c.module_numero} · {tc(c.module_nom)}</td>}
              <td><Badge tone={c.etat === "remis" ? "success" : "warning"}>{t(`s3.cr.state.${c.etat}`)}</Badge></td>
              {remis && <td>{c.remis_le ? formatDateTime(c.remis_le, lang) : "—"}</td>}
              <td>
                <button type="button" className={btn(space, c.etat === "remis" ? "soft" : "primary", true)} onClick={() => onOpen(c.id)}>
                  {c.etat === "remis" ? t("s3.cr.view") : t("s3.cr.write")}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Libellé traduit de la phase (repli : celui du serveur). */
function phaseLibelle(t: (key: string) => string, c: CompteRendu): string {
  const cle = `s3.cr.phase.${c.phase}`;
  const v = t(cle);
  return v === cle ? c.phase_libelle : v;
}

function CompteRenduPopup({ compte, onClose }: { compte: CompteRendu; onClose: () => void }) {
  const i18n = useI18n();
  const { t, lang } = i18n;
  const space = useSpace();
  const { notify } = useToast();
  const edit = compte.etat !== "remis";
  const [valeurs, setValeurs] = useState<Record<ChampCompteRendu, string>>(
    Object.fromEntries(CHAMPS_COMPTE_RENDU.map((c) => [c, compte[c] ?? ""])) as Record<ChampCompteRendu, string>,
  );
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [aiPending, setAiPending] = useState(false);
  const [aiGenerated, setAiGenerated] = useState(false);

  async function genererBrouillonIa() {
    setErreur(null);
    setAiPending(true);
    try {
      const draft = await comptesRendusApi.brouillonIa(compte.id, lang === "ar" ? "ar" : "fr");
      setValeurs((prev) => ({
        actions: draft.actions || prev.actions,
        ressources_humaines: draft.ressources_humaines || prev.ressources_humaines,
        moyens_materiels: draft.moyens_materiels || prev.moyens_materiels,
        bilan: draft.bilan || prev.bilan,
        difficultes: draft.difficultes || prev.difficultes,
      }));
      setAiGenerated(true);
      notify(t("s3.cr.aiReady"));
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setAiPending(false);
    }
  }

  async function envoyer(remettre: boolean) {
    setErreur(null);
    setPending(true);
    try {
      if (remettre) {
        await compteRenduActions.remettre(compte.id, valeurs);
        notify(t("s3.cr.handedIn"));
        onClose();
      } else {
        await compteRenduActions.enregistrer(compte.id, valeurs);
        notify(t("s3.cr.saved"));
      }
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  const champ = (c: ChampCompteRendu) => (
    <Field key={c} label={t(`s3.cr.f.${c}`)} wide>
      {edit ? (
        <TexteDictable rows={c === "actions" ? 5 : 3} maxLength={4000} value={valeurs[c]}
          onChange={(v) => setValeurs((x) => ({ ...x, [c]: v }))} />
      ) : (
        valeurs[c] ? <TexteTraduisible className="s3-prose" texte={valeurs[c]} /> : <p className="s3-prose">—</p>
      )}
    </Field>
  );

  return (
    <Drawer
      title={`${compte.rapport ?? compte.plan_reference} — M${compte.module_numero} · ${i18n.tc(compte.module_nom)}`}
      onClose={onClose}
      // La croix du tiroir ferme déjà : le pied ne garde que Enregistrer et Remettre.
      footer={edit && (
        <div className={`${space}-actions`}>
          {/* Relecture des lots 0-1 : pendant un exercice, l'IA qui aide est muette (le joueur rédige seul). */}
          {!(compte.plan_exercice && compte.plan_actif) && (
            <button
              type="button"
              className={btn(space, "soft")}
              disabled={pending || aiPending}
              onClick={() => void genererBrouillonIa()}
            >
              {aiPending ? t("s3.cr.aiGenerating") : t("s3.cr.aiDraft")}
            </button>
          )}
          <button type="button" className={btn(space)} disabled={pending || aiPending} onClick={() => void envoyer(false)}>{t("s3.save")}</button>
          <button type="button" className={btn(space, "primary")} disabled={pending || aiPending} onClick={() => void envoyer(true)}>{t("s3.cr.handIn")}</button>
        </div>
      )}
    >
      <p className="pro-sub">
        {compte.plan} · {t("s3.cr.phase")} : {phaseLibelle(t, compte)}
        {/* Qui rédige : le vrai titre du PCF du module (« Directeur de la Santé et de la Population · PCF module 3 »). */}
        {compte.autorite && <> · {lignePcf(i18n, compte.autorite, compte.module_numero)}</>}
      </p>
      {aiGenerated && <p className="pro-banner tone-info is-compact">{t("s3.cr.aiNotice")}</p>}
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
      {/* L5 : en relèvement, le PCF indique aussi où en sont les mesures de relèvement de son module. Relecture L5 : aussi
          depuis le compte rendu de l'urgence, pour un module libéré au relèvement qui suit sa mesure (santé, module 3) ;
          le composant ne montre rien hors du relèvement ou sans ligne pour ce module. */}
      {compte.plan_actif && (
        <SuiviReleveMesures planId={compte.plan_id} module={compte.module_numero} />
      )}
      <div className="pro-form">
        {CHAMPS_COMPTE_RENDU.map((c) =>
          CHAMPS_PRINCIPAUX.includes(c) ? champ(c) : (
            <details key={c} className="pro-plus is-wide" open={Boolean(compte[c]) || aiGenerated}>
              <summary>{t(`s3.cr.f.${c}`)}</summary>
              {champ(c)}
            </details>
          ),
        )}
      </div>
    </Drawer>
  );
}
