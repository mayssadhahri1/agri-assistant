import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { ADMIN, ETAT, fauxBackend, rendre, STATS } from "./outils";

describe("Connexion", () => {
  it("connecte un admin et ouvre le tableau de bord", async () => {
    const appels = fauxBackend({
      "POST /auth/login/json": { access_token: "abc", token_type: "bearer", user: ADMIN },
      "GET /admin/stats": STATS, "GET /assistant/etat": ETAT, "GET /expert/dossiers": [],
    });
    rendre(<App />);
    await userEvent.type(await screen.findByLabelText("Email ou téléphone"), "admin@agri.tn");
    await userEvent.type(screen.getByLabelText("Mot de passe"), "Admin1234");
    await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    expect(await screen.findByRole("heading", { name: "Tableau de bord", level: 1 })).toBeInTheDocument();
    expect(localStorage.getItem("agri.jeton")).toBe("abc");
    expect(appels[0].corps).toEqual({ identifiant: "admin@agri.tn", password: "Admin1234" });
  });

  it("refuse un compte agriculteur", async () => {
    fauxBackend({ "POST /auth/login/json": { access_token: "abc", token_type: "bearer", user: { ...ADMIN, role: "agriculteur" } } });
    rendre(<App />);
    await userEvent.type(await screen.findByLabelText("Email ou téléphone"), "agri@agri.tn");
    await userEvent.type(screen.getByLabelText("Mot de passe"), "Agri12345");
    await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("compte agriculteur");
    expect(localStorage.getItem("agri.jeton")).toBeNull();
  });

  it("affiche le message d'erreur du backend", async () => {
    fauxBackend({ "POST /auth/login/json": { __statut: 401, detail: "Identifiants incorrects" } });
    rendre(<App />);
    await userEvent.type(await screen.findByLabelText("Email ou téléphone"), "x@agri.tn");
    await userEvent.type(screen.getByLabelText("Mot de passe"), "mauvais1");
    await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Identifiants incorrects");
  });

  it("passe en arabe, de droite à gauche", async () => {
    fauxBackend({});
    rendre(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "العربية" }));
    await waitFor(() => expect(document.documentElement.dir).toBe("rtl"));
    expect(screen.getByRole("heading", { name: "الدخول إلى الإدارة" })).toBeInTheDocument();
  });
});
