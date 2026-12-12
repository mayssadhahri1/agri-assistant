// Aide aux tests : faux backend (fetch) + rendu avec tous les fournisseurs.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import { FournisseurAuth } from "../lib/auth";
import { FournisseurLangue } from "../lib/i18n";
import { FournisseurTheme } from "../lib/theme";

type Reponse = unknown | ((corps: unknown, init: RequestInit) => unknown);
export type Routes = Record<string, Reponse>;   // clé : "GET /admin/stats"

/** Remplace fetch : chaque route renvoie l'objet donné (ou une erreur si { __statut }). */
export function fauxBackend(routes: Routes) {
  const appels: { methode: string; chemin: string; corps: unknown }[] = [];
  const mock = vi.fn(async (url: string, init: RequestInit = {}) => {
    const methode = (init.method ?? "GET").toUpperCase();
    const chemin = url.replace(/^\/api/, "");
    const corps = typeof init.body === "string" ? JSON.parse(init.body) : init.body;
    appels.push({ methode, chemin, corps });
    const cle = `${methode} ${chemin.split("?")[0]}`;
    const cleComplete = `${methode} ${chemin}`;
    let rep = routes[cleComplete] ?? routes[cle];
    if (rep === undefined) return new Response(JSON.stringify({ detail: `Route inconnue : ${cle}` }), { status: 404 });
    if (typeof rep === "function") rep = (rep as (c: unknown, i: RequestInit) => unknown)(corps, init);
    const r = rep as { __statut?: number; detail?: string };
    if (r && r.__statut) return new Response(JSON.stringify({ detail: r.detail }), { status: r.__statut });
    return rep === null ? new Response(null, { status: 204 }) : new Response(JSON.stringify(rep), { status: 200, headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", mock);
  return appels;
}

export function rendre(ui: ReactNode, { url = "/", langue = "fr" as "fr" | "ar" } = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <FournisseurLangue initiale={langue}>
        <FournisseurTheme>
          <FournisseurAuth>
            <MemoryRouter initialEntries={[url]}>{ui}</MemoryRouter>
          </FournisseurAuth>
        </FournisseurTheme>
      </FournisseurLangue>
    </QueryClientProvider>,
  );
}

export const ADMIN = {
  id: 1, nom: "Admin", email: "admin@agri.tn", telephone: null, role: "admin", langue: "fr",
  actif: true, statut: "valide", valide_le: null, created_at: "2026-11-01T10:00:00",
};
export const EXPERT = { ...ADMIN, id: 2, nom: "Salma Expert", email: "expert@agri.tn", role: "expert" };

export function connecte(utilisateur = ADMIN) {
  localStorage.setItem("agri.jeton", "jeton-test");
  return { "GET /auth/me": utilisateur };
}

export const STATS = {
  comptes: { total: 12, par_statut: { valide: 9, en_attente: 2, refuse: 1 }, par_role: { agriculteur: 9, expert: 2, admin: 1 } },
  parcelles: { total: 7, par_culture: { olivier: 4, tomate: 2, agrumes: 1 } },
  conversations: 15,
  questions: { total: 40, par_langue: { fr: 25, ar: 15 }, reponses_assistant: 38 },
  photos: { total: 20, a_reprendre: 3, taux_qualite_ok: 85 },
  satisfaction: { nb_avis: 10, taux_utile: 80 },
  expert: { en_attente: 3, valide: 4, corrige: 2, rejete: 1 },
  assistant: {
    temps_moyen_s: 8.4, temps_max_s: 21, questions_sans_reponse: 2,
    maladies_frequentes: [{ diagnostic: "Œil de paon", nombre: 6 }, { diagnostic: "Mildiou", nombre: 3 }],
    outils: [
      { outil: "historique", appels: 38, echecs: 0, duree_moyenne_ms: 4 },
      { outil: "meteo", appels: 20, echecs: 1, duree_moyenne_ms: 410 },
      { outil: "maladie", appels: 18, echecs: 0, duree_moyenne_ms: 900 },
      { outil: "rag", appels: 38, echecs: 2, duree_moyenne_ms: 120 },
      { outil: "vlm", appels: 38, echecs: 2, duree_moyenne_ms: 7600 },
    ],
  },
  documents: 5,
};

export const ETAT = {
  ollama: true, modele: "qwen3-vl:2b-instruct", modele_installe: true, modeles: ["qwen3-vl:2b-instruct"],
  rag: true, rag_extraits: 320, rag_erreur: null, voix_entree: true, voix_lecture: true, agent: "langgraph", modele_maladies: true,
};
