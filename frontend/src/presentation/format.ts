// Mise en forme des dates selon la langue de l'interface.

export function formatDateTime(iso: string, lang: string): string {
  return new Intl.DateTimeFormat(lang === "ar" ? "ar-DZ" : "fr-FR", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(iso));
}

/** L6 : date seule (AAAA-MM-JJ du serveur), sans décalage de fuseau. */
export function formatDate(jour: string, lang: string): string {
  const [a, m, j] = jour.slice(0, 10).split("-").map(Number);
  return new Intl.DateTimeFormat(lang === "ar" ? "ar-DZ" : "fr-FR", { dateStyle: "full" }).format(new Date(a, m - 1, j));
}
