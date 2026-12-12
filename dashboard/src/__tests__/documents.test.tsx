import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { connecte, fauxBackend, rendre } from "./outils";

const DOC = { id: 4, titre: "Guide de l'olivier", fichier: "guide.pdf", type: "pdf", culture: "olivier", theme: "maladies",
  langue: "fr", region: "Sahel", saison: null, statut: "indexe", nb_chunks: 42, uploaded_by: 1, created_at: "2026-11-20T08:00:00" };

describe("Documents", () => {
  it("liste les documents avec leurs infos", async () => {
    fauxBackend({ ...connecte(), "GET /documents": [DOC], "GET /expert/dossiers": [] });
    rendre(<App />, { url: "/documents" });
    expect(await screen.findByText("Guide de l'olivier")).toBeInTheDocument();
    expect(screen.getByText("Indexé")).toBeInTheDocument();
    expect(screen.getByText("42 extraits")).toBeInTheDocument();
    expect(screen.getByText("Sahel")).toBeInTheDocument();
  });

  it("envoie un PDF avec ses infos (FormData)", async () => {
    const appels = fauxBackend({ ...connecte(), "GET /documents": [], "GET /expert/dossiers": [], "POST /documents": DOC });
    rendre(<App />, { url: "/documents" });
    await userEvent.click(await screen.findByRole("button", { name: /Ajouter un PDF/ }));
    const fenetre = screen.getByRole("dialog");
    expect(within(fenetre).getByRole("button", { name: "Ajouter" })).toBeDisabled();   // pas de fichier = pas d'envoi
    const fichier = new File(["%PDF-1.4"], "guide.pdf", { type: "application/pdf" });
    await userEvent.upload(within(fenetre).getByLabelText(/Fichier/), fichier);
    await userEvent.selectOptions(within(fenetre).getByLabelText("Culture"), "olivier");
    await userEvent.type(within(fenetre).getByLabelText("Région"), "Sahel");
    const bouton = within(fenetre).getByRole("button", { name: "Ajouter" });
    await userEvent.click(bouton);
    await screen.findByText("Enregistré");
    const envoi = appels.find((a) => a.methode === "POST")!.corps as FormData;
    expect(envoi.get("fichier")).toBeInstanceOf(File);
    expect(envoi.get("culture")).toBe("olivier");
    expect(envoi.get("region")).toBe("Sahel");
    expect(envoi.get("saison")).toBeNull();
  });

  it("teste la recherche et montre les extraits", async () => {
    const appels = fauxBackend({
      ...connecte(), "GET /documents": [DOC], "GET /expert/dossiers": [],
      "POST /documents/recherche": [{ source: "guide.pdf", page: 3, extrait: "L'œil de paon se traite au cuivre.", culture: "olivier", distance: 0.3, score_bm25: 2, score: 0.032 }],
    });
    rendre(<App />, { url: "/documents" });
    await userEvent.type(await screen.findByLabelText("Question"), "taches feuilles olivier");
    await userEvent.click(screen.getByRole("button", { name: "Chercher" }));
    expect(await screen.findByText("L'œil de paon se traite au cuivre.")).toBeInTheDocument();
    expect(appels.find((a) => a.chemin === "/documents/recherche")!.corps).toMatchObject({ question: "taches feuilles olivier", mode: "hybride", culture: null });
  });
});
