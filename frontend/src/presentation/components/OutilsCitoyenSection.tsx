// Suite 9, tâche 67a : ce que le citoyen connecté voit des outils des modules pour sa commune, pendant un plan réel :
// communiqués envoyés après validation de l'autorité, sites d'hébergement ouverts (places libres), routes fermées ou
// déviées avec leur consigne ; tâche 67b : secteurs où l'eau du robinet n'est pas potable (consigne) et points de
// distribution ouverts. Rien pendant un exercice ; le serveur ne renvoie que ce qui concerne sa commune.

import { useAuth } from "../../application/auth/useAuth";
import { useI18n } from "../../application/i18n";
import { useOutilsCitoyen } from "../../application/outilsMetier";
import { MAP_COLORS } from "../couleurs";
import { formatDateTime } from "../format";
import CarteOutils from "./CarteOutils";

export default function OutilsCitoyenSection() {
  const { t, lang } = useI18n();
  const { user } = useAuth();
  const citoyen = user?.role_code === "citoyen";
  const { data } = useOutilsCitoyen(citoyen);
  if (!citoyen || !data) return null;
  const vide = data.communiques.length === 0 && data.sites.length === 0 && data.axes.length === 0
    && data.eau.length === 0 && data.distributions.length === 0;
  const places = data.sites.filter((s) => s.latitude != null && s.longitude != null);
  return (
    <section className="zi-section" aria-labelledby="oc-titre">
      <h2 id="oc-titre">{t("oc.titre")}</h2>
      <p>{t("oc.lead")}</p>
      {vide && <p>{t("oc.vide")}</p>}
      {data.communiques.length > 0 && (
        <>
          <h3>{t("oc.communiques")}</h3>
          <ul className="zi-liste">
            {data.communiques.map((c) => (
              <li key={c.id}>
                <p lang={lang} dir={lang === "ar" ? "rtl" : "ltr"}>{lang === "ar" ? c.texte_ar : c.texte_fr}</p>
                {c.envoye_le && <small>{formatDateTime(c.envoye_le, lang)}</small>}
              </li>
            ))}
          </ul>
        </>
      )}
      {data.eau.length > 0 && (
        <>
          <h3>{t("oc.eau")}</h3>
          <ul className="zi-liste">
            {data.eau.map((e) => (
              <li key={e.id}><strong>{e.secteur}</strong> · {lang === "ar" ? e.consigne_ar : e.consigne_fr}</li>
            ))}
          </ul>
        </>
      )}
      {(places.length > 0 || data.axes.length > 0 || data.distributions.length > 0) && (
        <CarteOutils label={t("oc.carte")} traces={data.axes}
          reperes={[
            ...places.map((s) => ({ id: s.id, nom: s.nom, position: [s.latitude as number, s.longitude as number] as [number, number],
              couleur: MAP_COLORS.success })),
            ...data.distributions.map((d) => ({ id: `d${d.id}`, nom: d.nom, position: [d.latitude, d.longitude] as [number, number],
              couleur: MAP_COLORS.water })),
          ]} />
      )}
      {data.sites.length > 0 && (
        <>
          <h3>{t("oc.sites")}</h3>
          <ul className="zi-liste">
            {data.sites.map((s) => <li key={s.id}><strong>{s.nom}</strong> · {t("oc.places", { n: s.places_libres })}</li>)}
          </ul>
        </>
      )}
      {data.distributions.length > 0 && (
        <>
          <h3>{t("oc.distributions")}</h3>
          <ul className="zi-liste">
            {data.distributions.map((d) => <li key={d.id}><strong>{d.nom}</strong> · {t(`ot.nature.${d.nature}`)}</li>)}
          </ul>
        </>
      )}
      {data.axes.length > 0 && (
        <>
          <h3>{t("oc.axes")}</h3>
          <ul className="zi-liste">
            {data.axes.map((a) => (
              <li key={a.id}>
                <strong>{a.nom}</strong> · {t(`om.axe.etat.${a.etat}`)} · {lang === "ar" ? a.consigne_ar : a.consigne_fr}
                {a.deviation && ` ${t("om.axe.par", { d: a.deviation })}`}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
