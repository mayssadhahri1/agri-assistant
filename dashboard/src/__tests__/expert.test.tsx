import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { connecte, EXPERT, fauxBackend, rendre } from "./outils";

const MSG = { conversation_id: 1, langue: "fr", diagnostic: null, confiance: null, created_at: "2026-12-01T09:00:00", photos: [], sources: [], outils: [] };
const DOSSIER = {
  id: 3, statut: "en_attente", motif: "avis_negatif", created_at: "2026-12-01T09:05:00", culture: "olivier",
  question: { ...MSG, id: 10, role: "user", contenu: "Taches rondes sur les feuilles d'olivier", photos: [{ id: 1, url: "/uploads/p.jpg", qualite_ok: true }] },
  reponse: { ...MSG, id: 11, role: "assistant", contenu: "C'est probablement l'œil de paon.", diagnostic: "Œil de paon", confiance: 0.42,
    sources: [{ source: "guide_olivier.pdf", page: 12, extrait: "Le cycloconium…" }],
    outils: [{ outil: "rag", succes: true, resultat: "3 extraits", duree_ms: 120 }, { outil: "vlm", succes: true, resultat: "réponse", duree_ms: 7000 }] },
  avis: [{ utile: false, commentaire: "Ce n'est pas ça", created_at: "2026-12-01T09:04:00" }],
  correction: null, expert_nom: null, traite_le: null, dans_base: false,
};

// Sur un petit écran (jsdom), aucun dossier n'est ouvert d'office : on clique sur le premier
async function ouvrirPremier() {
  await userEvent.click(await screen.findByRole("button", { name: /Taches rondes/ }));
}

describe("File de l'expert", () => {
  it("affiche le dossier : question, photo, réponse, sources, outils, avis", async () => {
    fauxBackend({ ...connecte(EXPERT as never), "GET /expert/dossiers": [DOSSIER] });
    rendre(<App />, { url: "/expert" });
    await ouvrirPremier();
    expect((await screen.findAllByText("Taches rondes sur les feuilles d'olivier")).length).toBeGreaterThan(0);
    expect(screen.getByRole("img", { name: /Photo envoyée/ })).toHaveAttribute("src", "/api/uploads/p.jpg");
    expect(screen.getByText(/confiance 42 %/)).toBeInTheDocument();
    expect(screen.getByText(/guide_olivier.pdf/)).toBeInTheDocument();
    expect(screen.getByText("« Ce n'est pas ça »")).toBeInTheDocument();
  });

  it("corrige une réponse (la correction est obligatoire)", async () => {
    const appels = fauxBackend({
      ...connecte(EXPERT as never), "GET /expert/dossiers": [DOSSIER],
      "PATCH /expert/dossiers/3": { ...DOSSIER, statut: "corrige" },
    });
    rendre(<App />, { url: "/expert" });
    await ouvrirPremier();
    await userEvent.click(await screen.findByRole("radio", { name: /Corriger la réponse/ }));
    const zone = screen.getByLabelText(/Bonne réponse/);
    await userEvent.clear(zone);
    const bouton = screen.getByRole("button", { name: "Enregistrer la décision" });
    expect(bouton).toBeDisabled();
    await userEvent.type(zone, "C'est la tavelure : traiter au cuivre.");
    await userEvent.click(bouton);
    expect(await screen.findByText("Enregistré")).toBeInTheDocument();
    const envoi = appels.find((a) => a.methode === "PATCH")!;
    expect(envoi.corps).toEqual({ decision: "corrige", correction: "C'est la tavelure : traiter au cuivre." });
  });

  it("valide une réponse sans texte", async () => {
    const appels = fauxBackend({
      ...connecte(EXPERT as never), "GET /expert/dossiers": [DOSSIER],
      "PATCH /expert/dossiers/3": { ...DOSSIER, statut: "valide" },
    });
    rendre(<App />, { url: "/expert" });
    await ouvrirPremier();
    await userEvent.click(await screen.findByRole("radio", { name: /La réponse est bonne/ }));
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer la décision" }));
    await screen.findByText("Enregistré");
    expect(appels.find((a) => a.methode === "PATCH")!.corps).toEqual({ decision: "valide", correction: null });
  });
});

describe("Correction vers la base de connaissances", () => {
  it("ajoute une réponse corrigée à la base", async () => {
    const CORRIGE = { ...DOSSIER, statut: "corrige", correction: "Œil de paon : cuivre.", expert_nom: "Salma Expert",
      traite_le: "2026-12-01T10:00:00" };
    const appels = fauxBackend({ ...connecte(EXPERT as never), "GET /expert/dossiers": [CORRIGE],
      "POST /expert/dossiers/3/base": { ...CORRIGE, dans_base: true } });
    rendre(<App />, { url: "/expert" });
    await userEvent.click(await screen.findByRole("tab", { name: "Corrigé" }));
    await ouvrirPremier();
    await userEvent.click(await screen.findByRole("button", { name: "Ajouter à la base de connaissances" }));
    await screen.findByText("Enregistré");
    expect(appels.some((a) => a.methode === "POST" && a.chemin === "/expert/dossiers/3/base")).toBe(true);
  });

  it("exporte les réponses vérifiées pour le fine-tuning (fichier JSONL)", async () => {
    // jsdom ne sait pas créer d'URL de fichier : on la simule
    URL.createObjectURL = vi.fn(() => "blob:export");
    URL.revokeObjectURL = vi.fn();
    const appels = fauxBackend({ ...connecte(EXPERT as never), "GET /expert/dossiers": [DOSSIER],
      "GET /expert/export-finetuning": { id: 3 } });
    rendre(<App />, { url: "/expert" });
    await userEvent.click(await screen.findByRole("button", { name: /Exporter pour le fine-tuning/ }));
    await screen.findByText("Fichier corrections_experts.jsonl téléchargé");
    expect(appels.some((a) => a.chemin === "/expert/export-finetuning")).toBe(true);
  });
});
