// Tâche 61 : les quatre pages légales, publiques, en français et en arabe. Ce qui dépend de l'installation (éditeur,
// directeur de la publication, hébergeur, contact, responsable du traitement, numéro de déclaration à l'autorité
// nationale) vient des réglages de l'administrateur (GET /api/confidentialite) ; vide, la page affiche « à renseigner
// par l'administrateur ». Aucune de ces valeurs n'est écrite dans le code.
import type { ReactNode } from "react";
import { Link } from "react-router";
import { useI18n } from "../../application/i18n";
import { useAsync } from "../../application/useAsync";
import { MES_DONNEES_PATH } from "../../config";
import { confidentialiteApi, type Confidentialite } from "../../data/donneesApi";
import logo from "../assets/Logo CADM.png";
import LanguageToggle from "../components/LanguageToggle";
import NoticeConfidentialite from "../components/NoticeConfidentialite";
import LiensLegaux from "./LiensLegaux";
import { POLICES_GOOGLE } from "./ressourcesExternes";
import "./legal.css";

/** Date de la dernière modification du texte de ces pages (à changer avec le texte). */
export const MISE_A_JOUR = "17/12/2026";

function PageLegale({ titre, lead, children }: { titre: string; lead: string; children: ReactNode }) {
  const { t } = useI18n();
  return (
    <div className="page-legale">
      <header className="page-legale__haut">
        <Link to="/" className="page-legale__marque">
          <img src={logo} alt="" />
          <span>CADM</span>
        </Link>
        <div className="page-legale__actions">
          <Link to="/">{t("leg.retour")}</Link>
          <LanguageToggle />
        </div>
      </header>
      <main>
        <article>
          <h1>{t(titre)}</h1>
          <p className="page-legale__maj">{t("leg.maj", { d: MISE_A_JOUR })}</p>
          <p>{t(lead)}</p>
          {children}
        </article>
      </main>
      <LiensLegaux />
    </div>
  );
}

function useReglages() {
  return useAsync(() => confidentialiteApi.notice(), []);
}

/** Valeur réglée par l'administrateur, sinon « à renseigner par l'administrateur » bien visible. */
function Valeur({ v }: { v: string | null | undefined }) {
  const { t } = useI18n();
  return v ? <>{v}</> : <em className="a-renseigner">{t("s4.notice.aRenseigner")}</em>;
}

function Section({ titre, texte }: { titre: string; texte: string }) {
  const { t } = useI18n();
  return (
    <>
      <h2>{t(titre)}</h2>
      <p>{t(texte)}</p>
    </>
  );
}

export function MentionsLegalesPage() {
  const { t } = useI18n();
  const reglages = useReglages();
  const r: Partial<Confidentialite> = reglages.data ?? {};
  return (
    <PageLegale titre="leg.m.title" lead="leg.m.lead">
      {reglages.error && <p role="alert">{t("leg.charger")}</p>}
      <dl>
        <dt>{t("leg.m.editeur")}</dt>
        <dd><Valeur v={r.editeur_application} /></dd>
        <dt>{t("leg.m.publication")}</dt>
        <dd><Valeur v={r.responsable_publication} /></dd>
        <dt>{t("leg.m.hebergeur")}</dt>
        <dd><Valeur v={r.hebergeur} /></dd>
        <dt>{t("leg.m.contact")}</dt>
        <dd><Valeur v={r.contact_donnees} /></dd>
        <dt>{t("leg.m.declaration")}</dt>
        <dd><Valeur v={r.numero_declaration_anpdp} /></dd>
      </dl>
      <Section titre="leg.m.projet.t" texte="leg.m.projet" />
      <Section titre="leg.m.carte.t" texte="leg.m.carte" />
      <Section titre="leg.m.textes.t" texte="leg.m.textes" />
    </PageLegale>
  );
}

export function ConfidentialitePage() {
  const { t } = useI18n();
  const reglages = useReglages();
  return (
    <PageLegale titre="leg.c.title" lead="leg.c.lead">
      {/* Suite 4, tâche 27 : responsable, contact, finalités, données, base légale, destinataires, durées, droits. */}
      <NoticeConfidentialite />
      <Section titre="leg.c.pro.t" texte="leg.c.pro" />
      <Section titre="leg.c.journal.t" texte="leg.c.journal" />
      <Section titre="leg.c.ia.t" texte="leg.c.ia" />
      <Section titre="leg.c.securite.t" texte="leg.c.securite" />
      <h2>{t("leg.c.transfert.t")}</h2>
      <p>{t("leg.c.transfert")}</p>
      {POLICES_GOOGLE && <p>{t("leg.google")}</p>}
      <Section titre="leg.c.mineurs.t" texte="leg.c.mineurs" />
      <Section titre="leg.c.reclamation.t" texte="leg.c.reclamation" />
      <h2>{t("leg.c.declaration.t")}</h2>
      <p>
        {t("leg.c.declaration")} <Valeur v={reglages.data?.numero_declaration_anpdp} />
      </p>
      <p>
        <Link to={MES_DONNEES_PATH}>{t("leg.c.mesDonnees")}</Link>
      </p>
    </PageLegale>
  );
}

export function ConditionsPage() {
  return (
    <PageLegale titre="leg.u.title" lead="leg.u.lead">
      <Section titre="leg.u.objet.t" texte="leg.u.objet" />
      <Section titre="leg.u.urgence.t" texte="leg.u.urgence" />
      <Section titre="leg.u.signalement.t" texte="leg.u.signalement" />
      <Section titre="leg.u.abus.t" texte="leg.u.abus" />
      <Section titre="leg.u.compte.t" texte="leg.u.compte" />
      <Section titre="leg.u.alertes.t" texte="leg.u.alertes" />
      <Section titre="leg.u.ia.t" texte="leg.u.ia" />
      <Section titre="leg.u.dispo.t" texte="leg.u.dispo" />
      <Section titre="leg.u.textes.t" texte="leg.u.textes" />
    </PageLegale>
  );
}

const STOCKAGE = ["leg.k.jeton", "leg.k.reglages", "leg.k.commune", "leg.k.brouillon", "leg.k.fileSignalements", "leg.k.position", "leg.k.notif", "leg.k.agent", "leg.k.copie"];

export function CookiesPage() {
  const { t } = useI18n();
  return (
    <PageLegale titre="leg.k.title" lead="leg.k.lead">
      <h2>{t("leg.k.stock.t")}</h2>
      <p>{t("leg.k.stock")}</p>
      <ul>
        {STOCKAGE.map((cle) => (
          <li key={cle}>{t(cle)}</li>
        ))}
      </ul>
      {POLICES_GOOGLE && (
        <>
          <h2>{t("leg.k.autres.t")}</h2>
          <p>{t("leg.google")}</p>
        </>
      )}
      <Section titre="leg.k.effacer.t" texte="leg.k.effacer" />
    </PageLegale>
  );
}
