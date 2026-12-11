// Moyens matériels : chaque module accède aux siens. Le responsable (PCO) et le directeur (PCF) recensent ceux de
// leur module sur leur territoire et indiquent leur état ; l'agent les consulte ; les autorités voient ceux de
// leur territoire. Les moyens déclarés dans le plan ORSEC en vigueur y sont inscrits.

import { useState, type FormEvent } from "react";
import { useAuth } from "../../../application/auth/useAuth";
import { useI18n } from "../../../application/i18n";
import { moyenActions, useMoyens } from "../../../application/orsec";
import { errorMessage } from "../../../application/useAsync";
import { can } from "../../../domain/auth";
import { ETATS_MOYEN, TYPES_MOYEN, type EtatMoyen, type Moyen, type TypeMoyen } from "../../../domain/orsec";
import { useToast } from "../useToast";
import { Badge, Chips, Empty, Field, PageHead, type Tone } from "../ui";
import { BandeauHorsLigne } from "../HorsLigne";

const ETAT_TONE: Record<EtatMoyen, Tone> = { disponible: "success", engage: "info", indisponible: "danger" };
// L4 (tâche C) : « a_controler » = jamais contrôlé ou contrôle plus ancien que le délai réglé par l'administrateur.
type Filtre = "all" | EtatMoyen | "a_controler";
// Quantités (mêmes bornes que le serveur) : une réserve de la wilaya peut compter bien plus d'unités.
const QUANTITE_MAX_MOYEN = 9_999;
const QUANTITE_MAX_RESERVE = 999_999;

/** Date du jour (heure d'Algérie, UTC+1) au format AAAA-MM-JJ. */
function aujourdhuiAlgerie(): string {
  return new Date(Date.now() + 3_600_000).toISOString().slice(0, 10);
}

function dateCourte(iso: string, lang: string): string {
  const [a, m, j] = iso.slice(0, 10).split("-").map(Number);
  return new Intl.DateTimeFormat(lang === "ar" ? "ar-DZ" : "fr-FR", { dateStyle: "medium", timeZone: "UTC" }).format(
    new Date(Date.UTC(a, m - 1, j)),
  );
}

export default function MoyensPage() {
  const { user } = useAuth();
  const { t, lang } = useI18n();
  const moyens = useMoyens();
  const { notify } = useToast();
  const gere = can(user, "moyen:gerer");
  const [filtre, setFiltre] = useState<Filtre>("all");
  const [form, setForm] = useState<{ designation: string; type: TypeMoyen; quantite: number }>({ designation: "", type: "vehicule", quantite: 1 });
  const duModule = !!user?.module_id;
  // L4 (tâche C) : seuls les comptes de la wilaya saisissent une réserve (loi 24-04, art. 77 à 79 ; le serveur refuse).
  const typesSaisis = (Object.keys(TYPES_MOYEN) as TypeMoyen[]).filter(
    (type) => type !== "reserve" || user?.territoire_niveau === "wilaya",
  );
  const quantiteMax = form.type === "reserve" ? QUANTITE_MAX_RESERVE : QUANTITE_MAX_MOYEN;
  const [autreDate, setAutreDate] = useState<Record<number, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function run(action: () => Promise<unknown>, message: string) {
    setError(null);
    setPending(true);
    try {
      await action();
      notify(message);
      return true;
    } catch (err) {
      setError(errorMessage(err));
      return false;
    } finally {
      setPending(false);
    }
  }

  async function ajouter(e: FormEvent) {
    e.preventDefault();
    const entree = {
      designation: form.designation.trim(),
      type: form.type,
      quantite: Math.min(quantiteMax, Math.max(1, form.quantite || 1)),
    };
    if (await run(() => moyenActions.ajouter(entree), `Moyen ajouté : ${form.designation}`)) {
      setForm({ designation: "", type: form.type, quantite: 1 });
    }
  }

  const rows = moyens.data ?? [];
  const garde = (m: Moyen, f: Filtre) => f === "all" || (f === "a_controler" ? !!m.a_controler : m.etat === f);
  const visibles = rows.filter((m) => garde(m, filtre));
  const count = (f: Filtre) => rows.filter((m) => garde(m, f)).length;

  // L4 (tâche C) : contrôle d'un moyen (décret 19-59, art. 46 al. 3), saisi par le PCO ou le directeur du module.
  const controler = (m: Moyen, jour?: string) =>
    run(() => moyenActions.controler(m.id, jour ? { controle_le: jour } : {}), t("moy.controleFait", { quoi: m.designation }));

  const controle = (m: Moyen) => (
    <div className="moyens-etats">
      {m.a_controler && <Badge tone="warning">{t("moy.aControler")}</Badge>}
      <small>
        {m.controle_le ? t("moy.controleLe", { date: dateCourte(m.controle_le, lang) }) : t("moy.jamais")}
        {!m.a_controler && m.controle_echeance && <> · {t("moy.echeance", { date: dateCourte(m.controle_echeance, lang) })}</>}
      </small>
      {gere && (
        <>
          <button type="button" className="ad-btn ad-btn--soft ad-btn--small" disabled={pending} onClick={() => void controler(m)}>
            {t("moy.controlerAujourdhui")}
          </button>
          <input
            className="pro-input is-small"
            type="date"
            aria-label={`${t("moy.controleDate")} : ${m.designation}`}
            max={aujourdhuiAlgerie()}
            value={autreDate[m.id] ?? ""}
            onChange={(e) => setAutreDate({ ...autreDate, [m.id]: e.target.value })}
          />
          {autreDate[m.id] && (
            <button
              type="button"
              className="ad-btn ad-btn--soft ad-btn--small"
              disabled={pending}
              onClick={async () => {
                if (await controler(m, autreDate[m.id])) setAutreDate({ ...autreDate, [m.id]: "" });
              }}
            >
              OK
            </button>
          )}
        </>
      )}
    </div>
  );
  // Regroupement : par module pour le PCO (un seul module), par commune puis module pour les autres.
  const parType = duModule && user?.territoire_niveau === "commune";
  const groupes = new Map<string, Moyen[]>();
  for (const m of visibles) {
    const cle = duModule ? (parType ? t(`moy.type.${m.type}`) : m.commune) : `${m.commune} — module ${m.module_numero ?? "?"}`;
    groupes.set(cle, [...(groupes.get(cle) ?? []), m]);
  }

  // Tableau d'un groupe : l'organisme passe sous la désignation, le type n'est montré que s'il ne fait pas déjà
  // le titre du groupe, et l'état se change avec un petit menu (une seule commande par ligne).
  const tableau = (liste: Moyen[]) => (
    <div className="ad-table-wrap">
      <table className="ad-table">
        <thead>
          <tr><th>Moyen</th><th>Quantité</th>{!parType && <th>Type</th>}<th>État</th><th>{t("moy.controle")}</th></tr>
        </thead>
        <tbody>
          {liste.map((m) => (
            <tr key={m.id}>
              <td>
                <strong>{m.designation}</strong>
                {m.organisme_nom && <><br /><small>{m.organisme_nom}</small></>}
              </td>
              <td>{m.quantite}</td>
              {!parType && <td>{m.type in TYPES_MOYEN ? t(`moy.type.${m.type}`) : m.type}</td>}
              <td>
                <div className="moyens-etats">
                  <Badge tone={ETAT_TONE[m.etat]}>{t(`moy.etat.${m.etat}`)}</Badge>
                  {gere && (
                    <select className="pro-input is-small" aria-label={`Changer l'état de ${m.designation}`} value=""
                      disabled={pending}
                      onChange={(ev) => {
                        const e = ev.target.value as EtatMoyen;
                        if (e) void run(() => moyenActions.changerEtat(m.id, e), `${m.designation} : ${t(`moy.etat.${e}`).toLowerCase()}`);
                      }}>
                      <option value="">Changer…</option>
                      {(Object.keys(ETATS_MOYEN) as EtatMoyen[]).filter((e) => e !== m.etat).map((e) => (
                        <option key={e} value={e}>{t(`moy.etat.${e}`)}</option>
                      ))}
                    </select>
                  )}
                </div>
              </td>
              <td>{controle(m)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

  const resume = (liste: Moyen[]) =>
    (Object.keys(ETATS_MOYEN) as EtatMoyen[])
      .map((e) => [e, liste.filter((m) => m.etat === e).length] as const)
      .filter(([, n]) => n > 0)
      .map(([e, n]) => `${n} ${t(`moy.etat.${e}`).toLowerCase()}${n > 1 && lang === "fr" ? "s" : ""}`)
      .join(" · ");

  return (
    <div className="ad-page">
      <PageHead
        title={duModule ? `Moyens du module ${user?.module_numero ?? ""} — ${user?.territoire_nom ?? ""}` : "Moyens matériels"}
        lead={
          gere
            ? "Recensez vos moyens et tenez leur état à jour : la fiche du plan ORSEC les reprend."
            : duModule
              ? "Les moyens de votre module et leur état."
              : "Moyens des modules sur votre territoire. Ouvrez un groupe pour le détail."
        }
      />
      <BandeauHorsLigne majLe={moyens.majLe} horsLigne={moyens.horsLigne} />
      {(moyens.error || error) && <p className="pro-banner tone-danger is-compact">{moyens.error || error}</p>}

      {/* Le formulaire sert rarement : replié, il s'ouvre au clic. */}
      {gere && (
        <details className="pro-plus">
          <summary>+ Ajouter un moyen</summary>
          <form className="pro-form" onSubmit={ajouter}>
            <Field label="Désignation" wide>
              <input className="pro-input" required minLength={2} maxLength={120} value={form.designation}
                placeholder="Ex. : camion-citerne feux de forêts n° 3"
                onChange={(e) => setForm({ ...form, designation: e.target.value })} />
            </Field>
            <Field label="Type">
              <select className="pro-input" value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value as TypeMoyen })}>
                {typesSaisis.map((type) => <option key={type} value={type}>{t(`moy.type.${type}`)}</option>)}
              </select>
            </Field>
            <Field label="Quantité">
              <input className="pro-input" type="number" min={1} max={quantiteMax} value={form.quantite}
                onChange={(e) => setForm({ ...form, quantite: Number(e.target.value) || 1 })} />
            </Field>
            {form.type === "reserve" && <p className="pro-sub is-wide">{t("moy.reserveHint")}</p>}
            <div className="pro-form__actions">
              <button type="submit" className="ad-btn ad-btn--primary" disabled={pending}>Ajouter</button>
            </div>
          </form>
        </details>
      )}

      <Chips<Filtre>
        label="État"
        value={filtre}
        onChange={setFiltre}
        options={[
          { value: "all", label: "Tous", count: count("all") },
          { value: "disponible", label: "Disponibles", count: count("disponible") },
          { value: "engage", label: "Engagés", count: count("engage") },
          { value: "indisponible", label: "Indisponibles", count: count("indisponible") },
          { value: "a_controler", label: t("moy.filtreAControler"), count: count("a_controler") },
        ]}
      />
      {moyens.data && visibles.length === 0 && <Empty>Aucun moyen.</Empty>}

      {[...groupes.entries()].map(([titre, liste]) =>
        duModule ? (
          <section key={titre} className="moyens-groupe">
            <h2>{titre}</h2>
            {tableau(liste)}
          </section>
        ) : (
          // Autorités : une ligne par groupe avec son résumé ; le tableau s'ouvre au clic.
          <details key={titre} className="pro-plus moyens-groupe">
            <summary>{titre} — {resume(liste)}</summary>
            {tableau(liste)}
          </details>
        ),
      )}
    </div>
  );
}
