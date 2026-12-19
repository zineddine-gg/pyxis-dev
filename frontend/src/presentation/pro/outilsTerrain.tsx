// Suite 9, tâche 67b : outils métier des modules 6, 9, 11, 5, 3 et 13 dans le suivi du plan. Chaque outil est un choix
// de l'application, à écrire dans un futur OC ; les champs sont vides et remplis par le module, rien n'est inventé.
// - Modules 6, 9 et 11 : état d'un réseau par secteur ; la qualité de l'eau (module 9) donne la consigne au citoyen.
// - Modules 5 et 9 : points de distribution placés sur la carte, ouverts ou fermés.
// - Module 3 : places à l'hôpital et évacuations sanitaires, en chiffres seulement, sans aucun nom (loi 25-11).
// - Module 13 : recensement des dégâts, coûts estimés, rapport du module remis à l'autorité.
// Seul le module concerné écrit ; l'autorité et la Protection civile lisent. Le serveur reste juge des droits.

import { useState } from "react";
import { useI18n } from "../../application/i18n";
import { terrainActions, useDegats, useDistributions, useReseaux, useSante } from "../../application/outilsTerrain";
import { errorMessage } from "../../application/useAsync";
import type { Plan } from "../../domain/orsec";
import { CHAMP_MAX, PRECISION_OUTILS_MAX, type Point } from "../../domain/outilsMetier";
import {
  CATEGORIES_DEGATS,
  ETATS_RESEAU,
  GRAVITES_DEGATS,
  QUALITES_EAU,
  entier,
  tonReseau,
  type CategorieDegat,
  type EtatReseau,
  type GraviteDegat,
  type NatureDistribution,
  type QualiteEau,
  type Reseau,
} from "../../domain/outilsTerrain";
import { MAP_COLORS } from "../couleurs";
import CarteOutils, { type Repere } from "../components/CarteOutils";
import TexteDictable from "../components/TexteDictable";
import { formatDateTime } from "../format";
import { btn, useSpace } from "./space";
import { Badge, Chips, Empty, Field } from "./ui";
import { useToast } from "./useToast";

function Erreur({ err }: { err: string | null }) {
  return err ? <p className="pro-banner tone-danger is-compact is-wide" role="alert">{err}</p> : null;
}

function Chargement({ error }: { error: string | null }) {
  return error ? <p className="pro-banner tone-danger is-compact">{error}</p> : <p className="pro-sub">…</p>;
}

/* ---------------------------------------------------------------- réseaux (modules 6, 9 et 11) */

function Reseaux({ plan }: { plan: Plan }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const vue = useReseaux(plan.id, true);
  const [reseau, setReseau] = useState<Reseau | "">("");
  const [secteur, setSecteur] = useState("");
  const [etat, setEtat] = useState<EtatReseau | "">("");
  const [qualite, setQualite] = useState<QualiteEau | "">("");
  const [foyers, setFoyers] = useState("");
  const [edition, setEdition] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  if (!vue.data) return <Chargement error={vue.error} />;
  const v = vue.data;
  const enCours = edition !== null ? v.reseaux.find((r) => r.id === edition) : undefined;
  const reseauChoisi = enCours?.reseau ?? reseau;

  function vider() {
    setReseau(""); setSecteur(""); setEtat(""); setQualite(""); setFoyers(""); setEdition(null); setErr(null);
  }
  async function enregistrer() {
    if (!etat) return setErr(t("ot.res.etatRequis"));
    if (reseauChoisi === "eau" && !qualite) return setErr(t("ot.res.qualiteRequise"));
    const n = entier(foyers);
    if (n === undefined) return setErr(t("ot.nombreInvalide"));
    const q = reseauChoisi === "eau" ? (qualite || null) : null;
    try {
      if (edition !== null) {
        await terrainActions.etatReseau(edition, etat, q, n);
      } else {
        if (!reseau) return setErr(t("ot.res.reseauRequis"));
        if (!secteur.trim()) return setErr(t("ot.res.secteurRequis"));
        await terrainActions.creerReseau(plan.id, { reseau, secteur: secteur.trim(), etat, qualite: q, foyers_touches: n });
      }
      notify(t("ot.enregistre"));
      vider();
    } catch (e) {
      setErr(errorMessage(e));
    }
  }

  return (
    <section aria-labelledby="ot-res">
      <h3 id="ot-res">{t("ot.res.titre")}</h3>
      <p className="pro-sub">{t("ot.res.lead")}</p>
      {v.reseaux_ecriture.length > 0 && (
        <div className="pro-form">
          {edition === null ? (
            <>
              <Field label={t("ot.res.reseau")} wide>
                <Chips<Reseau | ""> label={t("ot.res.reseau")} value={reseau} onChange={(r) => { setReseau(r); setQualite(""); }}
                  options={v.reseaux_ecriture.map((r) => ({ value: r, label: t(`ot.reseau.${r}`) }))} />
              </Field>
              <Field label={t("ot.res.secteur")} hint={t("ot.res.secteurAide")}>
                <input className="pro-input" maxLength={CHAMP_MAX} value={secteur} onChange={(e) => setSecteur(e.target.value)} />
              </Field>
            </>
          ) : (
            <p className="pro-sub is-wide">
              {t("ot.res.changer", { reseau: t(`ot.reseau.${enCours?.reseau ?? "eau"}`), secteur: enCours?.secteur ?? "" })}
            </p>
          )}
          <Field label={t("ot.res.etat")} wide>
            <Chips<EtatReseau | ""> label={t("ot.res.etat")} value={etat} onChange={setEtat}
              options={ETATS_RESEAU.map((e) => ({ value: e, label: t(`ot.etat.${e}`) }))} />
          </Field>
          {reseauChoisi === "eau" && (
            <Field label={t("ot.res.qualite")} wide>
              <Chips<QualiteEau | ""> label={t("ot.res.qualite")} value={qualite} onChange={setQualite}
                options={QUALITES_EAU.map((q) => ({ value: q, label: t(`ot.qualite.${q}`) }))} />
            </Field>
          )}
          {reseauChoisi === "eau" && qualite && qualite !== "potable" && v.consignes_eau[qualite] && (
            <p className="pro-callout is-wide">{t("ot.res.consigneCitoyen")} {v.consignes_eau[qualite][lang === "ar" ? "ar" : "fr"]}</p>
          )}
          <Field label={t("ot.res.foyers")} hint={t("ot.facultatif")}>
            <input className="pro-input" inputMode="numeric" value={foyers} onChange={(e) => setFoyers(e.target.value)} />
          </Field>
          <Erreur err={err} />
          <div className="rc-actions is-wide">
            <button type="button" className={btn(space, "primary")} onClick={() => void enregistrer()}>{t("ot.enregistrer")}</button>
            {edition !== null && <button type="button" className={btn(space, "soft")} onClick={vider}>{t("om.fermer")}</button>}
          </div>
        </div>
      )}
      {v.reseaux.length === 0 ? (
        <Empty>{t("ot.res.vide")}</Empty>
      ) : (
        <ul className="pro-list">
          {v.reseaux.map((r) => (
            <li key={r.id}>
              <div className="pro-list__row">
                <strong>{t(`ot.reseau.${r.reseau}`)} · {r.secteur}</strong>{" "}
                <Badge tone={tonReseau(r.etat)}>{t(`ot.etat.${r.etat}`)}</Badge>{" "}
                {r.qualite && <Badge tone={r.qualite === "potable" ? "success" : "danger"}>{t(`ot.qualite.${r.qualite}`)}</Badge>}
              </div>
              {r.foyers_touches !== null && <p>{t("ot.res.foyersN", { n: r.foyers_touches })}</p>}
              {(r.consigne_fr || r.consigne_ar) && <p>{lang === "ar" ? r.consigne_ar : r.consigne_fr}</p>}
              <p className="pro-sub">{r.maj_fonction} · {formatDateTime(r.maj_le, lang)}</p>
              {v.reseaux_ecriture.includes(r.reseau) && edition !== r.id && (
                <button type="button" className={btn(space, "soft")}
                  onClick={() => { vider(); setEdition(r.id); setEtat(r.etat); setQualite(r.qualite ?? "");
                    setFoyers(r.foyers_touches === null ? "" : String(r.foyers_touches)); }}>
                  {t("ot.modifier")}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------- distribution (modules 5 et 9) */

function Distributions({ plan }: { plan: Plan }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const vue = useDistributions(plan.id, true);
  const [nom, setNom] = useState("");
  const [nature, setNature] = useState<NatureDistribution | "">("");
  const [position, setPosition] = useState<Point | null>(null);
  const [servies, setServies] = useState<Record<number, string>>({});
  const [err, setErr] = useState<string | null>(null);
  if (!vue.data) return <Chargement error={vue.error} />;
  const v = vue.data;
  const ecrire = v.natures_ecriture.length > 0;

  async function creer() {
    if (!nom.trim()) return setErr(t("ot.dis.nomRequis"));
    if (!nature) return setErr(t("ot.dis.natureRequise"));
    if (!position) return setErr(t("ot.dis.positionRequise"));
    try {
      await terrainActions.creerDistribution(plan.id, nom.trim(), nature, position[0], position[1]);
      notify(t("ot.enregistre"));
      setNom(""); setNature(""); setPosition(null); setErr(null);
    } catch (e) {
      setErr(errorMessage(e));
    }
  }
  async function changer(id: number, ouvert: boolean, actuel: number) {
    const saisi = servies[id];
    const n = saisi === undefined ? actuel : entier(saisi);
    if (n === undefined || n === null) return setErr(t("ot.nombreInvalide"));
    try {
      await terrainActions.etatDistribution(id, ouvert, n);
      notify(t("ot.enregistre"));
      setServies((s) => { const c = { ...s }; delete c[id]; return c; });
      setErr(null);
    } catch (e) {
      setErr(errorMessage(e));
    }
  }
  const reperes: Repere[] = [
    ...v.points.map((p) => ({ id: p.id, nom: p.nom, position: [p.latitude, p.longitude] as Point,
      couleur: p.ouvert ? MAP_COLORS.water : MAP_COLORS.neutral })),
    ...(position ? [{ id: "nouveau", nom: nom || "…", position, couleur: MAP_COLORS.info }] : []),
  ];

  return (
    <section aria-labelledby="ot-dis">
      <h3 id="ot-dis">{t("ot.dis.titre")}</h3>
      <p className="pro-sub">{t(ecrire ? "ot.dis.leadEcrire" : "ot.dis.lead")}</p>
      <CarteOutils label={t("ot.dis.carte")} traces={[]} reperes={reperes} onClic={ecrire ? setPosition : undefined} />
      {ecrire && (
        <div className="pro-form">
          <Field label={t("ot.dis.nom")}>
            <input className="pro-input" maxLength={CHAMP_MAX} value={nom} onChange={(e) => setNom(e.target.value)} />
          </Field>
          <Field label={t("ot.dis.nature")} wide>
            <Chips<NatureDistribution | ""> label={t("ot.dis.nature")} value={nature} onChange={setNature}
              options={v.natures_ecriture.map((n) => ({ value: n, label: t(`ot.nature.${n}`) }))} />
          </Field>
          <p className="pro-sub is-wide">{position ? t("ot.dis.place") : t("ot.dis.cliquer")}</p>
          <div className="rc-actions is-wide">
            <button type="button" className={btn(space, "primary")} onClick={() => void creer()}>{t("ot.dis.ouvrir")}</button>
          </div>
        </div>
      )}
      <Erreur err={err} />
      {v.points.length === 0 ? (
        <Empty>{t("ot.dis.vide")}</Empty>
      ) : (
        <ul className="pro-list">
          {v.points.map((p) => (
            <li key={p.id}>
              <div className="pro-list__row">
                <strong>{p.nom}</strong> <Badge tone={p.ouvert ? "success" : "neutral"}>{t(p.ouvert ? "ot.dis.ouvert" : "ot.dis.ferme")}</Badge>{" "}
                <span className="pro-sub">{t(`ot.nature.${p.nature}`)} · {t("om.module", { n: p.module_numero })}</span>
              </div>
              <p>{t("ot.dis.serviesN", { n: p.personnes_servies })}</p>
              <p className="pro-sub">{p.maj_fonction} · {formatDateTime(p.maj_le, lang)}</p>
              {v.module_numero === p.module_numero && (
                <div className="rc-actions">
                  <label>
                    {t("ot.dis.servies")}{" "}
                    <input className="pro-input" inputMode="numeric" value={servies[p.id] ?? String(p.personnes_servies)}
                      onChange={(e) => setServies({ ...servies, [p.id]: e.target.value })} />
                  </label>
                  <button type="button" className={btn(space, "soft")} onClick={() => void changer(p.id, p.ouvert, p.personnes_servies)}>
                    {t("ot.enregistrer")}
                  </button>
                  <button type="button" className={btn(space, "soft")} onClick={() => void changer(p.id, !p.ouvert, p.personnes_servies)}>
                    {t(p.ouvert ? "ot.dis.fermer" : "ot.dis.rouvrir")}
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------- santé (module 3), chiffres seulement */

function Sante({ plan }: { plan: Plan }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const vue = useSante(plan.id, true);
  const [etab, setEtab] = useState("");
  const [total, setTotal] = useState("");
  const [libres, setLibres] = useState("");
  const [placesEdit, setPlacesEdit] = useState<{ id: number; total: string; libres: string } | null>(null);
  const [hopital, setHopital] = useState("");
  const [depart, setDepart] = useState("");
  const [blesses, setBlesses] = useState("");
  const [err, setErr] = useState<string | null>(null);
  if (!vue.data) return <Chargement error={vue.error} />;
  const v = vue.data;

  async function action(fn: () => Promise<unknown>, apres: () => void) {
    try {
      await fn();
      notify(t("ot.enregistre"));
      apres();
      setErr(null);
    } catch (e) {
      setErr(errorMessage(e));
    }
  }
  function ajouter() {
    const tot = entier(total), lib = entier(libres);
    if (!etab.trim()) return setErr(t("ot.san.etabRequis"));
    if (tot == null || lib == null) return setErr(t("ot.nombreInvalide"));
    if (lib > tot) return setErr(t("ot.san.libresTropGrand"));
    void action(() => terrainActions.ajouterHopital(plan.id, etab.trim(), tot, lib), () => { setEtab(""); setTotal(""); setLibres(""); });
  }
  function places() {
    if (!placesEdit) return;
    const tot = entier(placesEdit.total), lib = entier(placesEdit.libres);
    if (tot == null || lib == null) return setErr(t("ot.nombreInvalide"));
    if (lib > tot) return setErr(t("ot.san.libresTropGrand"));
    void action(() => terrainActions.places(placesEdit.id, tot, lib), () => setPlacesEdit(null));
  }
  function evacuer() {
    const n = entier(blesses);
    if (!hopital) return setErr(t("ot.san.hopitalRequis"));
    if (!depart.trim()) return setErr(t("ot.san.departRequis"));
    if (n == null || n < 1) return setErr(t("ot.nombreInvalide"));
    void action(() => terrainActions.evacuer(plan.id, Number(hopital), depart.trim(), n), () => { setHopital(""); setDepart(""); setBlesses(""); });
  }

  return (
    <section aria-labelledby="ot-san">
      <h3 id="ot-san">{t("ot.san.titre")}</h3>
      <p className="pro-sub">{t("ot.san.lead")}</p>
      <p className="pro-banner tone-info is-compact">{t("ot.san.sansNom")}</p>
      <p>
        <Badge tone="info">{t("ot.san.litsLibres", { n: v.lits_libres, total: v.lits_total })}</Badge>{" "}
        <Badge tone={v.blesses_en_route > 0 ? "warning" : "neutral"}>{t("ot.san.enRoute", { n: v.blesses_en_route })}</Badge>
      </p>
      {v.peut_ecrire && (
        <div className="pro-form">
          <Field label={t("ot.san.etab")} hint={t("ot.san.etabAide")}>
            <input className="pro-input" maxLength={CHAMP_MAX} value={etab} onChange={(e) => setEtab(e.target.value)} />
          </Field>
          <Field label={t("ot.san.total")}>
            <input className="pro-input" inputMode="numeric" value={total} onChange={(e) => setTotal(e.target.value)} />
          </Field>
          <Field label={t("ot.san.libres")}>
            <input className="pro-input" inputMode="numeric" value={libres} onChange={(e) => setLibres(e.target.value)} />
          </Field>
          <div className="rc-actions is-wide">
            <button type="button" className={btn(space, "primary")} onClick={ajouter}>{t("ot.san.ajouter")}</button>
          </div>
        </div>
      )}
      {v.hopitaux.length === 0 ? (
        <Empty>{t("ot.san.vide")}</Empty>
      ) : (
        <ul className="pro-list">
          {v.hopitaux.map((h) => (
            <li key={h.id}>
              <div className="pro-list__row">
                <strong>{h.etablissement}</strong>{" "}
                <Badge tone={h.lits_libres === 0 ? "danger" : "success"}>{t("ot.san.litsLibres", { n: h.lits_libres, total: h.lits_total })}</Badge>
              </div>
              <p className="pro-sub">{h.maj_fonction} · {formatDateTime(h.maj_le, lang)}</p>
              {v.peut_ecrire && (placesEdit?.id === h.id ? (
                <div className="rc-actions">
                  <label>{t("ot.san.total")}{" "}
                    <input className="pro-input" inputMode="numeric" value={placesEdit.total}
                      onChange={(e) => setPlacesEdit({ ...placesEdit, total: e.target.value })} />
                  </label>
                  <label>{t("ot.san.libres")}{" "}
                    <input className="pro-input" inputMode="numeric" value={placesEdit.libres}
                      onChange={(e) => setPlacesEdit({ ...placesEdit, libres: e.target.value })} />
                  </label>
                  <button type="button" className={btn(space, "primary")} onClick={places}>{t("ot.enregistrer")}</button>
                  <button type="button" className={btn(space, "soft")} onClick={() => setPlacesEdit(null)}>{t("om.fermer")}</button>
                </div>
              ) : (
                <button type="button" className={btn(space, "soft")}
                  onClick={() => setPlacesEdit({ id: h.id, total: String(h.lits_total), libres: String(h.lits_libres) })}>
                  {t("ot.san.majPlaces")}
                </button>
              ))}
            </li>
          ))}
        </ul>
      )}
      <h4>{t("ot.san.evacTitre")}</h4>
      {v.peut_ecrire && v.hopitaux.length > 0 && (
        <div className="pro-form">
          <Field label={t("ot.san.vers")} wide>
            <Chips<string> label={t("ot.san.vers")} value={hopital} onChange={setHopital}
              options={v.hopitaux.map((h) => ({ value: String(h.id), label: h.etablissement }))} />
          </Field>
          <Field label={t("ot.san.depart")} hint={t("ot.san.departAide")}>
            <input className="pro-input" maxLength={CHAMP_MAX} value={depart} onChange={(e) => setDepart(e.target.value)} />
          </Field>
          <Field label={t("ot.san.blesses")}>
            <input className="pro-input" inputMode="numeric" value={blesses} onChange={(e) => setBlesses(e.target.value)} />
          </Field>
          <div className="rc-actions is-wide">
            <button type="button" className={btn(space, "primary")} onClick={evacuer}>{t("ot.san.evacuer")}</button>
          </div>
        </div>
      )}
      <Erreur err={err} />
      {v.evacuations.length === 0 ? (
        <Empty>{t("ot.san.evacVide")}</Empty>
      ) : (
        <ul className="pro-list">
          {v.evacuations.map((e) => (
            <li key={e.id}>
              <div className="pro-list__row">
                <strong>{e.reference}</strong>{" "}
                <Badge tone={e.etat === "arrivee" ? "success" : "warning"}>{t(`ot.san.etat.${e.etat}`)}</Badge>
              </div>
              <p>{t("ot.san.evacLigne", { n: e.blesses, depart: e.depart, vers: e.etablissement })}</p>
              <p className="pro-sub">{formatDateTime(e.arrive_le ?? e.cree_le, lang)}</p>
              {v.peut_ecrire && e.etat === "en_route" && (
                <button type="button" className={btn(space, "soft")}
                  onClick={() => void action(() => terrainActions.arriver(e.id), () => undefined)}>{t("ot.san.arrivee")}</button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------- dégâts (module 13) */

function Degats({ plan }: { plan: Plan }) {
  const { t, lang } = useI18n();
  const space = useSpace();
  const { notify } = useToast();
  const vue = useDegats(plan.id, true);
  const [lieu, setLieu] = useState("");
  const [categorie, setCategorie] = useState<CategorieDegat | "">("");
  const [gravite, setGravite] = useState<GraviteDegat | "">("");
  const [nombre, setNombre] = useState("");
  const [cout, setCout] = useState("");
  const [edition, setEdition] = useState<number | null>(null);
  const [observation, setObservation] = useState("");
  const [err, setErr] = useState<string | null>(null);
  if (!vue.data) return <Chargement error={vue.error} />;
  const v = vue.data;
  const nombreFr = (n: number) => n.toLocaleString(lang === "ar" ? "ar-DZ" : "fr-DZ");

  function vider() {
    setLieu(""); setCategorie(""); setGravite(""); setNombre(""); setCout(""); setEdition(null); setErr(null);
  }
  async function enregistrer() {
    const n = entier(nombre), c = entier(cout);
    if (!gravite) return setErr(t("ot.deg.graviteRequise"));
    if (n == null || n < 1 || c === undefined) return setErr(t("ot.nombreInvalide"));
    try {
      if (edition !== null) {
        await terrainActions.corrigerDegat(edition, gravite, n, c);
      } else {
        if (!lieu.trim()) return setErr(t("ot.deg.lieuRequis"));
        if (!categorie) return setErr(t("ot.deg.categorieRequise"));
        await terrainActions.ajouterDegat(plan.id, { lieu: lieu.trim(), categorie, gravite, nombre: n, cout_estime: c });
      }
      notify(t("ot.enregistre"));
      vider();
    } catch (e) {
      setErr(errorMessage(e));
    }
  }
  async function remettre() {
    try {
      await terrainActions.remettreRapport(plan.id, observation.trim());
      notify(t("ot.deg.remis"));
      setObservation("");
      setErr(null);
    } catch (e) {
      setErr(errorMessage(e));
    }
  }
  const cats = Object.entries(v.totaux.par_categorie);

  return (
    <section aria-labelledby="ot-deg">
      <h3 id="ot-deg">{t("ot.deg.titre")}</h3>
      <p className="pro-sub">{t("ot.deg.lead")}</p>
      <p>
        <Badge tone="info">{t("ot.deg.totalN", { n: nombreFr(v.totaux.nombre_total) })}</Badge>{" "}
        <Badge tone="neutral">{t("ot.deg.coutTotal", { c: nombreFr(v.totaux.cout_total) })}</Badge>{" "}
        {v.totaux.lignes_sans_cout > 0 && <Badge tone="warning">{t("ot.deg.sansCout", { n: v.totaux.lignes_sans_cout })}</Badge>}
      </p>
      {cats.length > 0 && (
        <ul className="pro-list">
          {cats.map(([cat, tot]) => (
            <li key={cat}>
              <strong>{t(`ot.categorie.${cat}`)}</strong> : {nombreFr(tot.nombre)} · {t("ot.deg.cout", { c: nombreFr(tot.cout) })}{" "}
              <span className="pro-sub">
                {GRAVITES_DEGATS.filter((g) => tot.par_gravite[g]).map((g) => `${t(`ot.gravite.${g}`)} ${tot.par_gravite[g]}`).join(" · ")}
              </span>
            </li>
          ))}
        </ul>
      )}
      {v.peut_ecrire && (
        <div className="pro-form">
          {edition === null ? (
            <>
              <Field label={t("ot.deg.lieu")} hint={t("ot.deg.lieuAide")}>
                <input className="pro-input" maxLength={CHAMP_MAX} value={lieu} onChange={(e) => setLieu(e.target.value)} />
              </Field>
              <Field label={t("ot.deg.categorie")} wide>
                <Chips<CategorieDegat | ""> label={t("ot.deg.categorie")} value={categorie} onChange={setCategorie}
                  options={CATEGORIES_DEGATS.map((c) => ({ value: c, label: t(`ot.categorie.${c}`) }))} />
              </Field>
            </>
          ) : (
            <p className="pro-sub is-wide">{t("ot.deg.corriger", { lieu: v.lignes.find((l) => l.id === edition)?.lieu ?? "" })}</p>
          )}
          <Field label={t("ot.deg.gravite")} wide>
            <Chips<GraviteDegat | ""> label={t("ot.deg.gravite")} value={gravite} onChange={setGravite}
              options={GRAVITES_DEGATS.map((g) => ({ value: g, label: t(`ot.gravite.${g}`) }))} />
          </Field>
          <Field label={t("ot.deg.nombre")}>
            <input className="pro-input" inputMode="numeric" value={nombre} onChange={(e) => setNombre(e.target.value)} />
          </Field>
          <Field label={t("ot.deg.coutChamp")} hint={t("ot.facultatif")}>
            <input className="pro-input" inputMode="numeric" value={cout} onChange={(e) => setCout(e.target.value)} />
          </Field>
          <div className="rc-actions is-wide">
            <button type="button" className={btn(space, "primary")} onClick={() => void enregistrer()}>{t("ot.enregistrer")}</button>
            {edition !== null && <button type="button" className={btn(space, "soft")} onClick={vider}>{t("om.fermer")}</button>}
          </div>
        </div>
      )}
      <Erreur err={err} />
      {v.lignes.length === 0 ? (
        <Empty>{t("ot.deg.vide")}</Empty>
      ) : (
        <ul className="pro-list">
          {v.lignes.map((l) => (
            <li key={l.id}>
              <div className="pro-list__row">
                <strong>{l.lieu}</strong> <Badge tone={l.gravite === "legers" ? "neutral" : "warning"}>{t(`ot.gravite.${l.gravite}`)}</Badge>{" "}
                <span className="pro-sub">{t(`ot.categorie.${l.categorie}`)}</span>
              </div>
              <p>{nombreFr(l.nombre)} · {l.cout_estime === null ? t("ot.deg.coutInconnu") : t("ot.deg.cout", { c: nombreFr(l.cout_estime) })}</p>
              <p className="pro-sub">{l.maj_fonction} · {formatDateTime(l.maj_le, lang)}</p>
              {v.peut_ecrire && edition !== l.id && (
                <button type="button" className={btn(space, "soft")}
                  onClick={() => { vider(); setEdition(l.id); setGravite(l.gravite); setNombre(String(l.nombre));
                    setCout(l.cout_estime === null ? "" : String(l.cout_estime)); }}>{t("ot.modifier")}</button>
              )}
            </li>
          ))}
        </ul>
      )}
      <h4>{t("ot.deg.rapports")}</h4>
      {v.peut_ecrire && v.lignes.length > 0 && (
        <div className="pro-form">
          <Field label={t("ot.deg.observation")} wide hint={t("ot.facultatif")}>
            <TexteDictable rows={2} maxLength={PRECISION_OUTILS_MAX} value={observation} onChange={setObservation} />
          </Field>
          <div className="rc-actions is-wide">
            <button type="button" className={btn(space, "primary")} onClick={() => void remettre()}>{t("ot.deg.remettre")}</button>
          </div>
        </div>
      )}
      {v.rapports.length === 0 ? (
        <Empty>{t("ot.deg.rapportsVide")}</Empty>
      ) : (
        <ul className="pro-list">
          {v.rapports.map((r) => (
            <li key={r.id}>
              <strong>{r.reference}</strong>{" "}
              <span>{t("ot.deg.totalN", { n: nombreFr(r.totaux.nombre_total) })} · {t("ot.deg.coutTotal", { c: nombreFr(r.totaux.cout_total) })}</span>
              {r.observation && <p>{r.observation}</p>}
              <p className="pro-sub">{r.remis_fonction} · {formatDateTime(r.remis_le, lang)}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Sections de la tâche 67b, montrées selon les droits que le serveur renvoie (/outils/droits). */
export function OutilsTerrain({ plan, droits }: {
  plan: Plan;
  droits: { reseaux: boolean; distributions: boolean; sante: boolean; degats: boolean };
}) {
  return (
    <>
      {droits.reseaux && <Reseaux plan={plan} />}
      {droits.distributions && <Distributions plan={plan} />}
      {droits.sante && <Sante plan={plan} />}
      {droits.degats && <Degats plan={plan} />}
    </>
  );
}
