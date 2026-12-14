// Suite 5 : nom d'un module dans la langue de l'écran. Le serveur envoie le nom français du module (« module.nom ») ;
// en arabe, le nom arabe vient du référentiel des modules (saisi par l'administrateur), chargé une seule fois.

import { useEffect, useState } from "react";
import { referentielApi } from "../data/orsecApi";
import { useI18n } from "./i18n";

let noms: Promise<Map<number, string>> | null = null;

function nomsArabes(): Promise<Map<number, string>> {
  noms ??= referentielApi
    .get()
    .then((r) => new Map(r.modules.filter((m) => m.nom_arabe).map((m) => [m.numero, m.nom_arabe])))
    .catch(() => {
      noms = null;
      return new Map<number, string>();
    });
  return noms;
}

/** `nomModule(numero, nomFrancais)` : le nom arabe du module en arabe (s'il est connu), le nom reçu sinon. */
export function useNomModule(): (numero: number, defaut: string) => string {
  const { lang } = useI18n();
  const [arabes, setArabes] = useState<Map<number, string> | null>(null);
  useEffect(() => {
    if (lang !== "ar") return;
    let vivant = true;
    void nomsArabes().then((m) => {
      if (vivant) setArabes(m);
    });
    return () => {
      vivant = false;
    };
  }, [lang]);
  return (numero, defaut) => (lang === "ar" && arabes?.get(numero)) || defaut;
}
