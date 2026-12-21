// Administrateur : demandes des PCF pour créer les comptes de leurs agents sans compte (e-mail nomprenom@cadm.dz,
// mot de passe initial nomprenom + année + code secret, tâche 97). Créer tous les comptes de la demande, ou refuser avec un motif.

import { useState } from "react";
import { useSearchParams } from "react-router";
import { demandeComptesActions, useDemandesComptes } from "../../../application/sprint3";
import { useI18n } from "../../../application/i18n";
import { errorMessage } from "../../../application/useAsync";
import { demandesComptesApi } from "../../../data/sprint3Api";
import type { DemandeComptes } from "../../../domain/redaction";
import { formatDateTime } from "../../format";
import { ReasonDialog } from "../dialogs";
import { btn, useSpace } from "../space";
import { useToast } from "../useToast";
import { Badge, Drawer, Empty, PageHead } from "../ui";
import { ETAT_DEMANDE_TONE } from "../etatsRedaction";
import { useConfirmer } from "../useConfirmer";

const ANNEE = new Date().getFullYear();

export default function DemandesComptesPage() {
  const { t, lang, tc } = useI18n();
  const space = useSpace();
  const [params] = useSearchParams();
  const demandes = useDemandesComptes();
  const [ouverte, setOuverte] = useState<number | null>(Number(params.get("id")) || null);
  const rows = demandes.data ?? [];
  const courante = rows.find((d) => d.id === ouverte) ?? null;

  return (
    <div className={space === "ad" ? "ad-page" : "rc-page"}>
      <PageHead title={t("dc.adminTitle")} lead={t("dc.adminLead")} />
      {demandes.error && <p className="pro-banner tone-danger is-compact">{demandes.error}</p>}
      {demandes.data && rows.length === 0 && <Empty>{t("dc.empty")}</Empty>}
      {rows.length > 0 && (
        <div className={`${space}-table-wrap`}>
          <table className={`${space}-table`}>
            <thead>
              <tr>
                <th>{t("dc.date")}</th><th>{t("dc.requester")}</th><th>{t("dc.module")}</th><th>{t("dc.commune")}</th>
                <th>{t("dc.count", { n: "" }).trim()}</th><th>{t("dc.state")}</th><th />
              </tr>
            </thead>
            <tbody>
              {rows.map((d) => (
                <tr key={d.id}>
                  <td>{formatDateTime(d.cree_le, lang)}</td>
                  <td>{d.demandeur}</td>
                  <td>{d.module_numero}. {tc(d.module_nom)}</td>
                  <td>{d.territoire}</td>
                  <td>{d.lignes.length}</td>
                  <td><Badge tone={ETAT_DEMANDE_TONE[d.etat]}>{t(`dc.state.${d.etat}`)}</Badge></td>
                  <td>
                    <button type="button" className={btn(space, d.peut_traiter ? "primary" : "soft", true)} onClick={() => setOuverte(d.id)}>
                      {t("dc.open2")}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {courante && <DemandeDrawer demande={courante} onClose={() => setOuverte(null)} />}
    </div>
  );
}

function DemandeDrawer({ demande, onClose }: { demande: DemandeComptes; onClose: () => void }) {
  const confirmer = useConfirmer();
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify, fail } = useToast();
  const [refus, setRefus] = useState(false);
  const [pending, setPending] = useState(false);
  const aCreer = demande.lignes.filter((l) => l.statut === "a_creer").length;

  async function creer() {
    if (!(await confirmer(t("dc.confirmCreate", { n: aCreer, m: demande.module_numero })))) return;
    setPending(true);
    try {
      await demandeComptesActions.traiter(demande.id, true);
      notify(t("dc.createdOk"));
    } catch (err) {
      fail(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <Drawer
        title={`${t("dc.adminTitle")} — ${demande.demandeur}`}
        onClose={onClose}
        footer={
          <div className={`${space}-actions`}>
            <button type="button" className={btn(space)} onClick={() => demandesComptesApi.csv(demande).catch((e) => fail(errorMessage(e)))}>
              {t("dc.download")}
            </button>
            {demande.peut_traiter && (
              <>
                <button type="button" className={btn(space)} disabled={pending} onClick={() => setRefus(true)}>{t("dc.refuse")}</button>
                <button type="button" className={btn(space, "primary")} disabled={pending} onClick={() => void creer()}>{t("dc.create")}</button>
              </>
            )}
          </div>
        }
      >
        <p>
          <Badge tone={ETAT_DEMANDE_TONE[demande.etat]}>{t(`dc.state.${demande.etat}`)}</Badge>{" "}
          <span className="pro-sub">
            {t("dc.module")} {demande.module_numero} · {demande.territoire} · {formatDateTime(demande.cree_le, lang)}
          </span>
        </p>
        {demande.traitee_par && demande.traitee_le && (
          <p className="pro-sub">{t("dc.processedBy", { p: demande.traitee_par, d: formatDateTime(demande.traitee_le, lang) })}</p>
        )}
        {demande.motif_refus && <p className="pro-banner tone-warning is-compact">{t("dc.refused", { m: demande.motif_refus })}</p>}
        {demande.peut_traiter && <p className="pro-banner tone-info is-compact">{t("dc.rule", { annee: ANNEE })}</p>}
        <div className={`${space}-table-wrap`}>
          <table className={`${space}-table`}>
            <thead>
              <tr>
                <th>{t("s3.p.nomPrenom")}</th><th>{t("dc.email")}</th><th>{t("s3.p.tels")}</th>
                <th>{demande.etat === "traitee" ? t("dc.password") : t("dc.state")}</th>
              </tr>
            </thead>
            <tbody>
              {demande.lignes.map((l) => (
                <tr key={l.email}>
                  <td>
                    <strong>{l.prenom} {l.nom}</strong>
                    <small className="s3-email">{l.fonction}{l.categorie ? ` · ${t(`s3.cat.${l.categorie}`)}` : ""}</small>
                  </td>
                  <td><code>{l.email}</code><small className="s3-email">{l.commune}</small></td>
                  <td><span className="s3-tels"><span>{l.telephone}</span><span>{l.telephone2}</span></span></td>
                  <td>
                    {demande.etat === "traitee" && l.mot_de_passe_initial ? <code>{l.mot_de_passe_initial}</code>
                      : l.statut ? t(`dc.status.${l.statut}`) : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Drawer>
      {refus && (
        <ReasonDialog
          title={t("dc.refuse")}
          label={t("dc.refuseLabel")}
          phrases="refusCompte"
          confirmLabel={t("dc.refuse")}
          danger
          onConfirm={async (motif) => {
            await demandeComptesActions.traiter(demande.id, false, motif);
            notify(t("dc.refusedOk"));
          }}
          onClose={() => setRefus(false)}
        />
      )}
    </>
  );
}
