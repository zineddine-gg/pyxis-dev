// Agents sans compte : le PCF dresse la liste (à la main ou depuis un import CSV), la vérifie, la télécharge
// et demande à l'administrateur de la wilaya de créer les comptes (nomprenom@cadm.dz, mot de passe initial
// nomprenom + année de création). Suivi de ses demandes sous la fiche.

import { useEffect, useState, type ReactNode } from "react";
import { demandeComptesActions, useDemandesComptes } from "../../../application/sprint3";
import { useI18n } from "../../../application/i18n";
import { errorMessage } from "../../../application/useAsync";
import { demandesComptesApi } from "../../../data/sprint3Api";
import {
  CATEGORIES,
  PERSONNE_A_CREER_VIDE,
  telephoneValide,
  type Categorie,
  type DemandeComptes,
  type PersonneACreer,
  type VerificationComptes,
} from "../../../domain/redaction";
import { telechargerCsv } from "../../csv";
import { formatDateTime } from "../../format";
import { btn, useSpace } from "../space";
import { useToast } from "../useToast";
import { Badge, Drawer, type Tone } from "../ui";

export const ETAT_DEMANDE_TONE: Record<DemandeComptes["etat"], Tone> = { en_attente: "warning", traitee: "success", refusee: "danger" };
const ANNEE = new Date().getFullYear();

const vide = (p: PersonneACreer) => !p.nom.trim() && !p.prenom.trim() && !p.telephone.trim() && !p.telephone2.trim();

export function csvComptes(lignes: PersonneACreer[], module?: number): (string | number | null | undefined)[][] {
  return [
    ["nom", "prenom", "email", "fonction", "categorie", "telephone", "telephone2", "commune", "module"],
    ...lignes.map((l) => [l.nom, l.prenom, l.email, l.fonction, l.categorie, l.telephone, l.telephone2, l.commune, module]),
  ];
}

/** Liste des agents sans compte, vérifiée par le serveur, puis envoyée à l'administrateur. */
export function DemandeComptesDrawer({
  ficheId, module, initial, onClose,
}: { ficheId: number; module: number; initial?: PersonneACreer[]; onClose: () => void }) {
  const { t } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const [rows, setRows] = useState<PersonneACreer[]>(() =>
    initial?.length ? initial.map((p) => ({ ...PERSONNE_A_CREER_VIDE, ...p })) : [{ ...PERSONNE_A_CREER_VIDE }]);
  const [communes, setCommunes] = useState<{ id: number; nom: string }[]>([]);
  const [verif, setVerif] = useState<VerificationComptes | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    demandesComptesApi.communes().then(setCommunes, (err) => setErreur(errorMessage(err)));
  }, []);
  const choixCommune = communes.length > 1;
  const pleines = rows.filter((p) => !vide(p));
  const maj = (i: number, champ: keyof PersonneACreer, v: string | number | null) => {
    setVerif(null);
    setRows(rows.map((x, j) => (j === i ? { ...x, [champ]: v } : x)));
  };

  async function verifier(): Promise<VerificationComptes | null> {
    setErreur(null);
    setPending(true);
    try {
      const resultat = await demandeComptesActions.verifier(ficheId, pleines);
      setVerif(resultat);
      return resultat;
    } catch (err) {
      setErreur(errorMessage(err));
      return null;
    } finally {
      setPending(false);
    }
  }

  async function envoyer() {
    if (!verif) return;
    setPending(true);
    setErreur(null);
    try {
      await demandeComptesActions.envoyer(ficheId, verif.lignes);
      notify(t("dc.sent"));
      onClose();
    } catch (err) {
      setErreur(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  const pret = verif !== null && verif.erreurs.length === 0 && verif.lignes.length > 0;
  return (
    <Drawer
      title={t("dc.title")}
      onClose={onClose}
      footer={
        <div className={`${space}-actions`}>
          <button type="button" className={btn(space)} onClick={onClose}>{t("s3.cancel")}</button>
          {!pret && (
            <button type="button" className={btn(space, "primary")} disabled={pending || pleines.length === 0} onClick={() => void verifier()}>
              {t("dc.verify")}
            </button>
          )}
          {pret && (
            <>
              <button type="button" className={btn(space)} onClick={() => telechargerCsv(`comptes_a_creer_module_${module}.csv`, csvComptes(verif?.lignes ?? [], module))}>
                {t("dc.download")}
              </button>
              <button type="button" className={btn(space, "primary")} disabled={pending} onClick={() => void envoyer()}>{t("dc.send")}</button>
            </>
          )}
        </div>
      }
    >
      <p className="pro-sub">{t("dc.lead")}</p>
      <p className="pro-banner tone-info is-compact">{t("dc.rule", { annee: ANNEE })}</p>
      {erreur && <p className="pro-banner tone-danger is-compact">{erreur}</p>}
      {verif && verif.erreurs.length > 0 && (
        <div className="pro-banner tone-danger is-compact">
          <strong>{t("dc.errors", { n: verif.erreurs.length })}</strong>
          <ul className="s3-errors">
            {verif.erreurs.map((e) => <li key={`${e.rang}-${e.message}`}>{t("dc.line", { n: e.rang })} — {e.message}</li>)}
          </ul>
        </div>
      )}
      {pret && <p className="pro-banner tone-success is-compact">{t("dc.verified", { n: verif?.lignes.length ?? 0 })}</p>}

      {/* Une carte par agent (lisible dans la fenêtre comme sur téléphone). */}
      <ol className="dc-rows">
        {rows.map((p, i) => {
          const proposee = (verif?.lignes ?? []).find((l) => l.nom === p.nom.trim().replace(/\s+/g, " ") && l.prenom === p.prenom.trim().replace(/\s+/g, " "));
          const champ = (label: string, input: ReactNode) => <label className="dc-field"><span>{label}</span>{input}</label>;
          return (
            <li key={i} className="dc-row">
              <div className="dc-row__head">
                <strong>{t("dc.line", { n: i + 1 })}</strong>
                {pret && proposee?.email && <code>{proposee.email}</code>}
                <button type="button" className={btn(space, "soft", true)} aria-label={t("s3.remove")}
                  onClick={() => { setVerif(null); setRows(rows.length > 1 ? rows.filter((_, j) => j !== i) : [{ ...PERSONNE_A_CREER_VIDE }]); }}>×</button>
              </div>
              {champ(t("s3.p.nom"), <input className="pro-input" maxLength={60} value={p.nom} onChange={(e) => maj(i, "nom", e.target.value)} />)}
              {champ(t("s3.p.prenom"), <input className="pro-input" maxLength={60} value={p.prenom} onChange={(e) => maj(i, "prenom", e.target.value)} />)}
              {champ(t("s3.p.fonctionModule"), <input className="pro-input" maxLength={120} value={p.fonction} placeholder="Agent de module"
                onChange={(e) => maj(i, "fonction", e.target.value)} />)}
              {champ(t("s3.p.categorie"), (
                <select className="pro-input" value={p.categorie || "execution"} onChange={(e) => maj(i, "categorie", e.target.value as Categorie)}>
                  {CATEGORIES.map((c) => <option key={c} value={c}>{t(`s3.cat.${c}`)}</option>)}
                </select>
              ))}
              {(["telephone", "telephone2"] as const).map((nom) => (
                <span key={nom} className="dc-field-wrap">
                  {champ(t(nom === "telephone" ? "s3.p.tel1" : "s3.p.tel2"), (
                    <input className={`pro-input${p[nom] && !telephoneValide(p[nom]) ? " is-invalid" : ""}`} inputMode="tel" placeholder="05 / 06 / 07…"
                      value={p[nom]} onChange={(e) => maj(i, nom, e.target.value)} />
                  ))}
                </span>
              ))}
              {choixCommune && champ(t("dc.commune"), (
                <select className="pro-input" value={p.commune_id ?? ""} onChange={(e) => maj(i, "commune_id", e.target.value ? Number(e.target.value) : null)}>
                  <option value="">{t("dc.chooseCommune")}</option>
                  {communes.map((c) => <option key={c.id} value={c.id}>{c.nom}</option>)}
                </select>
              ))}
            </li>
          );
        })}
      </ol>
      <button type="button" className={btn(space, "soft", true)} onClick={() => { setVerif(null); setRows([...rows, { ...PERSONNE_A_CREER_VIDE }]); }}>
        + {t("dc.addRow")}
      </button>
    </Drawer>
  );
}

/** Suivi des demandes du PCF : en attente, comptes créés (à ajouter à la fiche), refusées (motif). */
export function MesDemandesComptes() {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { fail } = useToast();
  const demandes = useDemandesComptes();
  const rows = demandes.data ?? [];
  if (rows.length === 0) return null;
  return (
    <details className="s3-csv" open={rows.some((d) => d.etat !== "refusee")}>
      <summary>{t("dc.mine")} ({rows.length})</summary>
      <ul className="dc-mine">
        {rows.map((d) => (
          <li key={d.id}>
            <span>
              <Badge tone={ETAT_DEMANDE_TONE[d.etat]}>{t(`dc.state.${d.etat}`)}</Badge>{" "}
              {formatDateTime(d.cree_le, lang)} · {t("dc.count", { n: d.lignes.length })} · {d.lignes.map((l) => `${l.prenom} ${l.nom}`).join(", ")}
            </span>
            {d.etat === "traitee" && <small className="pro-sub">{t("dc.created")}</small>}
            {d.etat === "refusee" && d.motif_refus && <small className="pro-sub">{t("dc.refused", { m: d.motif_refus })}</small>}
            <button type="button" className={btn(space, "soft", true)} onClick={() => demandesComptesApi.csv(d).catch((e) => fail(errorMessage(e)))}>CSV</button>
          </li>
        ))}
      </ul>
    </details>
  );
}
