// Petit client HTTP pour le backend : ajoute le jeton, transforme les erreurs en messages clairs.
const BASE_API: string = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") || "/api";

const CLE_JETON = "agri.jeton";

export function lireJeton(): string | null {
  try {
    return localStorage.getItem(CLE_JETON);
  } catch {
    return null;
  }
}

export function ecrireJeton(jeton: string | null): void {
  try {
    if (jeton) localStorage.setItem(CLE_JETON, jeton);
    else localStorage.removeItem(CLE_JETON);
  } catch {
    /* navigation privée : le jeton reste en mémoire seulement */
  }
}

export class ErreurApi extends Error {
  constructor(public statut: number, message: string) {
    super(message);
  }
}

// Appelée quand le jeton n'est plus valable (401) : l'application revient à la connexion
let surDeconnexion: () => void = () => {};
export function quandDeconnecte(fn: () => void) {
  surDeconnexion = fn;
}

/** Texte lisible à partir d'une erreur FastAPI (detail texte ou liste de validation). */
function messageErreur(corps: unknown, statut: number): string {
  const detail = (corps as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((d: { msg?: string; loc?: unknown[] }) => (d.msg ?? "").replace(/^Value error, /, ""))
      .filter(Boolean)
      .join(" · ");
  }
  return `Erreur ${statut}`;
}

export async function api<T>(chemin: string, options: RequestInit = {}): Promise<T> {
  const entetes = new Headers(options.headers);
  const jeton = lireJeton();
  if (jeton) entetes.set("Authorization", `Bearer ${jeton}`);
  if (options.body && !(options.body instanceof FormData) && !entetes.has("Content-Type")) {
    entetes.set("Content-Type", "application/json");
  }
  let reponse: Response;
  try {
    reponse = await fetch(BASE_API + chemin, { ...options, headers: entetes });
  } catch {
    throw new ErreurApi(0, "Le serveur ne répond pas. Vérifiez que le backend est lancé.");
  }
  if (reponse.status === 401 && jeton) surDeconnexion();
  if (reponse.status === 204) return undefined as T;
  const corps = await reponse.json().catch(() => null);
  if (!reponse.ok) throw new ErreurApi(reponse.status, messageErreur(corps, reponse.status));
  return corps as T;
}

/** Adresse complète d'un fichier servi par le backend (photos : /uploads/...). */
export function urlFichier(chemin: string): string {
  return chemin.startsWith("http") ? chemin : BASE_API + chemin;
}

/** Texte lisible d'une erreur (ErreurApi ou autre). */
export function texteErreur(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

/** Télécharge un fichier protégé par le jeton (ex. export JSONL) et l'enregistre sous `nom`. */
export async function telecharger(chemin: string, nom: string): Promise<void> {
  const entetes = new Headers();
  const jeton = lireJeton();
  if (jeton) entetes.set("Authorization", `Bearer ${jeton}`);
  const reponse = await fetch(BASE_API + chemin, { headers: entetes }).catch(() => {
    throw new ErreurApi(0, "Le serveur ne répond pas. Vérifiez que le backend est lancé.");
  });
  if (!reponse.ok) throw new ErreurApi(reponse.status, messageErreur(await reponse.json().catch(() => null), reponse.status));
  const lien = document.createElement("a");
  lien.href = URL.createObjectURL(await reponse.blob());
  lien.download = nom;
  lien.click();
  URL.revokeObjectURL(lien.href);
}
