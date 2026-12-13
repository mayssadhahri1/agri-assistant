import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { ADMIN, connecte, fauxBackend, rendre } from "./outils";

const ACTIVITE = { nb_parcelles: 0, nb_questions: 0, derniere_activite: null };
const COMPTES = [
  { ...ADMIN, ...ACTIVITE, id: 5, nom: "Ali Ben Salah", email: "ali@agri.tn", role: "agriculteur", statut: "en_attente" },
  { ...ADMIN, ...ACTIVITE, id: 6, nom: "Fatma Trabelsi", email: "fatma@agri.tn", role: "agriculteur", statut: "valide",
    nb_parcelles: 2, nb_questions: 7, derniere_activite: "2026-12-10T09:00:00" },
  { ...ADMIN, ...ACTIVITE },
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
    expect(screen.getByText("2 parcelles, 7 questions")).toBeInTheDocument();
    // l'admin connecté peut se modifier, mais ni se désactiver ni se supprimer
    const ligneAdmin = screen.getByText("admin@agri.tn").closest("tr")!;
    await userEvent.click(within(ligneAdmin).getByRole("button", { name: /Plus d'actions/ }));
    expect(screen.getByRole("menuitem", { name: "Modifier le compte" })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: "Désactiver" })).toBeNull();
    expect(screen.queryByRole("menuitem", { name: "Supprimer le compte" })).toBeNull();
    await userEvent.keyboard("{Escape}");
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

describe("Comptes : modifier, mot de passe, supprimer", () => {
  it("modifie le rôle d'un compte", async () => {
    const appels = fauxBackend({
      ...connecte(), "GET /admin/users": COMPTES, "GET /expert/dossiers": [],
      "PATCH /admin/users/6": (c: unknown) => ({ ...COMPTES[1], ...(c as object) }),
    });
    rendre(<App />, { url: "/comptes" });
    await userEvent.click(await screen.findByRole("tab", { name: /Validé/ }));
    const ligne = screen.getByText("Fatma Trabelsi").closest("tr")!;
    await userEvent.click(within(ligne).getByRole("button", { name: /Plus d'actions/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Modifier le compte" }));
    const fenetre = screen.getByRole("dialog");
    expect(within(fenetre).getByLabelText("Nom")).toHaveValue("Fatma Trabelsi");
    expect(within(fenetre).queryByLabelText(/Mot de passe/)).toBeNull();
    await userEvent.selectOptions(within(fenetre).getByLabelText("Rôle"), "expert");
    await userEvent.click(within(fenetre).getByRole("button", { name: "Enregistrer" }));
    await screen.findByText("Enregistré");
    expect(appels.find((a) => a.methode === "PATCH")!.corps).toMatchObject({ nom: "Fatma Trabelsi", role: "expert" });
  });

  it("donne un nouveau mot de passe", async () => {
    const appels = fauxBackend({
      ...connecte(), "GET /admin/users": COMPTES, "GET /expert/dossiers": [],
      "POST /admin/users/5/mot-de-passe": { message: "Mot de passe modifié" },
    });
    rendre(<App />, { url: "/comptes" });
    const ligne = (await screen.findByText("Ali Ben Salah")).closest("tr")!;
    await userEvent.click(within(ligne).getByRole("button", { name: /Plus d'actions/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Nouveau mot de passe" }));
    const fenetre = screen.getByRole("dialog");
    await userEvent.type(within(fenetre).getByLabelText(/^Nouveau mot de passe/), "Nouveau2026");
    await userEvent.click(within(fenetre).getByRole("button", { name: "Enregistrer" }));
    await screen.findByText("Enregistré");
    expect(appels.find((a) => a.methode === "POST")!.corps).toEqual({ nouveau_mot_de_passe: "Nouveau2026" });
  });

  it("supprime un compte après avoir tapé son nom", async () => {
    const appels = fauxBackend({
      ...connecte(), "GET /admin/users": COMPTES, "GET /expert/dossiers": [], "DELETE /admin/users/5": null,
    });
    rendre(<App />, { url: "/comptes" });
    const ligne = (await screen.findByText("Ali Ben Salah")).closest("tr")!;
    await userEvent.click(within(ligne).getByRole("button", { name: /Plus d'actions/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Supprimer le compte" }));
    const fenetre = screen.getByRole("dialog");
    const bouton = within(fenetre).getByRole("button", { name: "Supprimer définitivement" });
    expect(bouton).toBeDisabled();
    await userEvent.type(within(fenetre).getByRole("textbox"), "Ali Ben Salah");
    await userEvent.click(bouton);
    await screen.findByText("Enregistré");
    expect(appels.some((a) => a.methode === "DELETE" && a.chemin === "/admin/users/5")).toBe(true);
  });
});
