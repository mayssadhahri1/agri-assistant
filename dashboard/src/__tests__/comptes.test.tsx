import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { ADMIN, connecte, fauxBackend, rendre } from "./outils";

const COMPTES = [
  { ...ADMIN, id: 5, nom: "Ali Ben Salah", email: "ali@agri.tn", role: "agriculteur", statut: "en_attente" },
  { ...ADMIN, id: 6, nom: "Fatma Trabelsi", email: "fatma@agri.tn", role: "agriculteur", statut: "valide" },
  ADMIN,
];

describe("Comptes", () => {
  it("valide une inscription en attente", async () => {
    const appels = fauxBackend({
      ...connecte(), "GET /admin/users": COMPTES, "GET /expert/dossiers": [],
      "PATCH /admin/users/5/valider": { ...COMPTES[0], statut: "valide" },
    });
    rendre(<App />, { url: "/comptes" });
    const ligne = (await screen.findByText("Ali Ben Salah")).closest("tr")!;
    expect(screen.queryByText("Fatma Trabelsi")).toBeNull();        // onglet « En attente » par défaut
    await userEvent.click(within(ligne).getByRole("button", { name: /Valider/ }));
    expect(await screen.findByText("Enregistré")).toBeInTheDocument();
    expect(appels.some((a) => a.methode === "PATCH" && a.chemin === "/admin/users/5/valider")).toBe(true);
  });

  it("filtre par onglet et par recherche, et ne propose pas de se désactiver soi-même", async () => {
    fauxBackend({ ...connecte(), "GET /admin/users": COMPTES, "GET /expert/dossiers": [] });
    rendre(<App />, { url: "/comptes" });
    await screen.findByText("Ali Ben Salah");
    await userEvent.click(screen.getByRole("tab", { name: /Validé/ }));
    expect(screen.getByText("Fatma Trabelsi")).toBeInTheDocument();
    const ligneAdmin = screen.getByText("admin@agri.tn").closest("tr")!;
    expect(within(ligneAdmin).queryByRole("button")).toBeNull();
    await userEvent.type(screen.getByLabelText(/Rechercher/), "fatma");
    expect(screen.queryByText("admin@agri.tn")).toBeNull();
  });

  it("crée un compte expert", async () => {
    const appels = fauxBackend({
      ...connecte(), "GET /admin/users": COMPTES, "GET /expert/dossiers": [],
      "POST /admin/users": (c: unknown) => ({ ...ADMIN, id: 9, ...(c as object), statut: "valide" }),
    });
    rendre(<App />, { url: "/comptes" });
    await userEvent.click(await screen.findByRole("button", { name: /Créer un compte/ }));
    const fenetre = screen.getByRole("dialog");
    await userEvent.type(within(fenetre).getByLabelText("Nom"), "Dr Karim");
    await userEvent.type(within(fenetre).getByLabelText("Email"), "karim@agri.tn");
    await userEvent.type(within(fenetre).getByLabelText(/Mot de passe/), "Expert123");
    await userEvent.click(within(fenetre).getByRole("button", { name: "Créer le compte" }));
    expect(await screen.findByText("Enregistré")).toBeInTheDocument();
    const envoi = appels.find((a) => a.methode === "POST")!;
    expect(envoi.corps).toMatchObject({ nom: "Dr Karim", email: "karim@agri.tn", role: "expert", telephone: null });
  });
});
