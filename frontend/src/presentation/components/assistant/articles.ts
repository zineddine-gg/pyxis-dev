// Articles exacts sous une réponse de l'assistant (17/12) : les textes officiels indexés portent sur chaque ligne
// leur référence, par exemple « [Décret 19-59, art. 43] Art. 43. — Les modules… ». On retrouve ces lignes dans les
// passages renvoyés par la recherche, on les regroupe par article et on garde ceux qui parlent de la question.
// Le texte montré est celui des documents, mot pour mot : il fait foi, pas la phrase écrite par le modèle.
import type { PassageRetrouve } from "../../../data/assistantApi";

export type ArticleTrouve = { reference: string; article: string; texte: string; complet: boolean; langue: "fr" | "ar" };

const LIGNE = /^\[((?:Loi|Décret) [\d-]+), (art\. (?:1er|\d+(?: bis(?: \d+)?)?)|visas)\]\s?(.*)$/;
// Texte arabe du Journal officiel : « [المرسوم 19-59، المادة 43] المادة 43: … ».
const LIGNE_AR = /^\[((?:القانون|المرسوم) [\d-]+)، (المادة (?:الأولى|\d+))\]\s?(.*)$/;
const MAX_ARTICLES = 3;
const MAX_CARACTERES = 900;

function mots(texte: string): Set<string> {
  const simple = texte
    .toLowerCase()
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9؀-ۿ]+/g, " ");
  return new Set(simple.split(" ").filter((m) => m.length >= 4));
}

export function articlesTrouves(passages: PassageRetrouve[] | undefined, question: string, reponse: string): ArticleTrouve[] {
  if (!passages || passages.length === 0) return [];
  const ordre: string[] = [];
  const lignes = new Map<string, { reference: string; article: string; textes: string[] }>();
  for (const passage of passages) {
    for (const brute of (passage.texte || "").split(/\r?\n/)) {
      const m = brute.trim().match(LIGNE) ?? brute.trim().match(LIGNE_AR);
      if (!m || m[2] === "visas" || !m[3].trim()) continue;
      const cle = `${m[1]}|${m[2]}`;
      let entree = lignes.get(cle);
      if (!entree) {
        entree = { reference: m[1], article: m[2], textes: [] };
        lignes.set(cle, entree);
        ordre.push(cle);
      }
      // Les morceaux se chevauchent : une même ligne n'est gardée qu'une fois.
      if (!entree.textes.includes(m[3].trim())) entree.textes.push(m[3].trim());
    }
  }
  if (ordre.length === 0) return [];
  const motsQuestion = mots(question);
  const motsReponse = mots(reponse);
  const notes = ordre.map((cle, rang) => {
    const entree = lignes.get(cle)!;
    const contenu = mots(entree.textes.join(" "));
    let note = 0;
    for (const m of motsQuestion) if (contenu.has(m)) note += 2;
    for (const m of motsReponse) if (contenu.has(m)) note += 1;
    return { cle, rang, note };
  });
  return notes
    .filter((n) => n.note > 0)
    .sort((a, b) => b.note - a.note || a.rang - b.rang)
    .slice(0, MAX_ARTICLES)
    .sort((a, b) => a.rang - b.rang)
    .map(({ cle }) => {
      const entree = lignes.get(cle)!;
      const debut = /^(?:Art\s*\.|الماد)/.test(entree.textes[0]);
      let texte = entree.textes.join("\n");
      const coupe = texte.length > MAX_CARACTERES;
      if (coupe) texte = `${texte.slice(0, MAX_CARACTERES).trimEnd()} …`;
      return { reference: entree.reference, article: entree.article, texte: debut ? texte : `… ${texte}`, complet: debut && !coupe, langue: entree.article.startsWith("المادة") ? "ar" : "fr" };
    });
}
