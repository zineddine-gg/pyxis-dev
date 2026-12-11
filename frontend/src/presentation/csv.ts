// Fichier CSV produit dans le navigateur (séparateur « ; », BOM UTF-8 pour Excel).

export function telechargerCsv(nom: string, lignes: (string | number | null | undefined)[][]): void {
  const cellule = (v: string | number | null | undefined) => {
    const s = String(v ?? "");
    return /[;"\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const texte = `﻿${lignes.map((l) => l.map(cellule).join(";")).join("\n")}\n`;
  const url = URL.createObjectURL(new Blob([texte], { type: "text/csv;charset=utf-8" }));
  const lien = document.createElement("a");
  lien.href = url;
  lien.download = nom;
  document.body.appendChild(lien);
  lien.click();
  lien.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
