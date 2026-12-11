// Version mobile des tableaux : chaque cellule reçoit l'intitulé de sa colonne (data-label), que la feuille
// mobile.css affiche devant la valeur quand le tableau devient une pile de cartes (écran de téléphone).
// Un seul observateur pour toute l'application : les tableaux ajoutés ou rechargés sont étiquetés aussitôt.

const TABLEAUX = "table.rc-table, table.ad-table, table.pro-table";

function etiqueter(tableau: HTMLTableElement): void {
  const entetes = [...tableau.querySelectorAll<HTMLTableCellElement>(":scope > thead > tr:first-child > th")];
  if (!entetes.length) return;
  const intitules: string[] = [];
  for (const th of entetes) {
    const texte = (th.textContent ?? "").trim();
    for (let i = 0; i < (th.colSpan || 1); i += 1) intitules.push(texte);
  }
  tableau.classList.add("is-cartes");
  for (const ligne of tableau.querySelectorAll<HTMLTableRowElement>(":scope > tbody > tr")) {
    let colonne = 0;
    for (const cellule of ligne.cells) {
      const intitule = intitules[colonne] ?? "";
      if (cellule.dataset.label !== intitule) cellule.dataset.label = intitule;
      colonne += cellule.colSpan || 1;
    }
  }
}

function toutEtiqueter(): void {
  document.querySelectorAll<HTMLTableElement>(TABLEAUX).forEach(etiqueter);
}

export function activerTableauxMobiles(): void {
  if (typeof window === "undefined" || typeof MutationObserver === "undefined") return;
  let prevu = false;
  const planifier = () => {
    if (prevu) return;
    prevu = true;
    requestAnimationFrame(() => {
      prevu = false;
      toutEtiqueter();
    });
  };
  new MutationObserver(planifier).observe(document.body, { childList: true, subtree: true, characterData: true });
  planifier();
}
