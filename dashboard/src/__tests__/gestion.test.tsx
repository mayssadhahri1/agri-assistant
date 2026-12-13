import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { connecte, EXPERT, fauxBackend, rendre } from "./outils";

const PARCELLE = {
  id: 3, nom: "Oliveraie du Sahel", culture: "olivier", surface_ha: 2.5, gps: true, date_plantation: "2015-03-01",
  created_at: "2026-11-01T10:00:00", proprietaire: { id: 5, nom: "Ali Ben Salah" },
  nb_conversations: 2, nb_questions: 6, nb_traitements: 3, derniere_question: "2026-12-10T09:00:00",
};
const MSG = { conversation_id: 8, langue: "fr", diagnostic: null, confiance: null, created_at: "2026-12-10T09:00:00",
  photos: [], sources: [], outils: [] };
const CONV = {
  id: 8, titre: null, created_at: "2026-12-10T08:00:00", agriculteur: { id: 5, nom: "Ali Ben Salah" },
  parcelle: "Oliveraie du Sahel", culture: "olivier", nb_questions: 1, derniere_question: "Taches sur les feuilles",
  derniere_date: "2026-12-10T09:00:00", dernier_diagnostic: "Œil de paon", langue: "fr", avec_photos: true, a_verifier: true,
};
const DETAIL = { id: 8, parcelle_id: 3, titre: null, created_at: "2026-12-10T08:00:00", nb_messages: 2, messages: [
  { ...MSG, id: 20, role: "user", contenu: "Taches sur les feuilles" },
  { ...MSG, id: 21, role: "assistant", contenu: "C'est l'œil de paon.", diagnostic: "Œil de paon", confiance: 0.8,
    outils: [{ outil: "rag", succes: true, resultat: "2 extraits", duree_ms: 90 }] },
] };
const PARAMS = { vlm_modele: "qwen3-vl:2b-instruct", modeles_installes: ["qwen3-vl:2b-instruct", "llava:7b"], ollama: true,
  seuil_confiance: 0.5, rag_actif: true, rag_nb_passages: 3, vlm_max_mots: 700, modifie_le: null, modifie_par: null };

describe("Gestion par l'administrateur", () => {
  it("liste les parcelles et en supprime une", async () => {
    const appels = fauxBackend({ ...connecte(), "GET /admin/parcelles": [PARCELLE], "GET /expert/dossiers": [],
      "DELETE /admin/parcelles/3": null });
    rendre(<App />, { url: "/parcelles" });
    const ligne = (await screen.findByText("Oliveraie du Sahel")).closest("tr")!;
    expect(within(ligne).getByText("Localisée")).toBeInTheDocument();
    expect(within(ligne).getByText("Ali Ben Salah")).toBeInTheDocument();
    await userEvent.click(within(ligne).getByRole("button", { name: /Plus d'actions/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Supprimer" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Supprimer définitivement" }));
    await screen.findByText("Enregistré");
    expect(appels.some((a) => a.methode === "DELETE" && a.chemin === "/admin/parcelles/3")).toBe(true);
  });

  it("lit une conversation complète et filtre par culture", async () => {
    const appels = fauxBackend({ ...connecte(), "GET /admin/conversations": [CONV], "GET /conversations/8": DETAIL,
      "GET /expert/dossiers": [] });
    rendre(<App />, { url: "/conversations" });
    await userEvent.click(await screen.findByRole("button", { name: /Taches sur les feuilles/ }));
    expect(await screen.findByText("C'est l'œil de paon.")).toBeInTheDocument();
    expect(screen.getByText("confiance 80 %")).toBeInTheDocument();
    expect(screen.getByText("2 extraits")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Culture"), "olivier");
    await screen.findByRole("button", { name: /Taches sur les feuilles/ });
    expect(appels.some((a) => a.chemin === "/admin/conversations?culture=olivier")).toBe(true);
  });

  it("montre le journal de l'agent et filtre les échecs", async () => {
    const appels = fauxBackend({ ...connecte(), "GET /expert/dossiers": [], "GET /admin/journal": [
      { id: 1, outil: "meteo", succes: false, entree: "35.8, 10.6", sortie: "Open-Meteo ne répond pas", duree_ms: 3000,
        created_at: "2026-12-10T09:00:00", message_id: 21, conversation_id: 8, question: "Faut-il traiter ?" },
    ] });
    rendre(<App />, { url: "/journal" });
    expect(await screen.findByText("Open-Meteo ne répond pas")).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("Échecs seulement"));
    await screen.findByText("Open-Meteo ne répond pas");
    expect(appels.some((a) => a.chemin === "/admin/journal?echecs=true")).toBe(true);
  });

  it("change le modèle et le seuil de confiance", async () => {
    const appels = fauxBackend({ ...connecte(), "GET /expert/dossiers": [], "GET /admin/parametres": PARAMS,
      "PATCH /admin/parametres": (c: unknown) => ({ ...PARAMS, ...(c as object), modifie_par: "Admin" }) });
    rendre(<App />, { url: "/assistant" });
    const enregistrer = await screen.findByRole("button", { name: "Enregistrer" });
    expect(enregistrer).toBeDisabled();                    // rien n'a changé
    await userEvent.click(screen.getByRole("radio", { name: "llava:7b" }));
    await userEvent.click(screen.getByRole("switch", { name: /Base de connaissances/ }));
    await userEvent.click(enregistrer);
    await screen.findByText("Enregistré");
    expect(appels.find((a) => a.methode === "PATCH")!.corps).toMatchObject({ vlm_modele: "llava:7b", rag_actif: false });
  });

  it("un expert n'a pas accès aux pages d'administration", async () => {
    fauxBackend({ ...connecte(EXPERT as never), "GET /expert/dossiers": [] });
    rendre(<App />, { url: "/parcelles" });
    expect(await screen.findByRole("heading", { name: "File de l'expert", level: 1 })).toBeInTheDocument();
    for (const nom of ["Parcelles", "Conversations", "Journal de l'agent", "Assistant IA"]) {
      expect(screen.queryByRole("link", { name: nom })).toBeNull();
    }
  });
});
