import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { connecte, ETAT, EXPERT, fauxBackend, rendre, STATS } from "./outils";

describe("Tableau de bord", () => {
  it("montre les indicateurs, la chaîne de l'agent et l'état du système", async () => {
    fauxBackend({ ...connecte(), "GET /admin/stats": STATS, "GET /assistant/etat": ETAT, "GET /expert/dossiers": [] });
    rendre(<App />);
    expect(await screen.findByText("Questions posées")).toBeInTheDocument();
    expect(screen.getByText("80 %")).toBeInTheDocument();                       // satisfaction
    expect(screen.getByText(/2 en attente de validation/)).toBeInTheDocument(); // comptes à valider
    const chaine = screen.getByRole("list", { name: "Chaîne de l'agent" });
    expect(within(chaine).getAllByRole("listitem")).toHaveLength(5);
    expect(within(chaine).getByText("Réponse (VLM)")).toBeInTheDocument();
    expect(within(chaine).getByText("7.6 s")).toBeInTheDocument();
    expect(await screen.findByText("qwen3-vl:2b-instruct")).toBeInTheDocument();
    expect(screen.getByText("Œil de paon")).toBeInTheDocument();
  });

  it("chaque graphique a sa vue en tableau", async () => {
    fauxBackend({ ...connecte(), "GET /admin/stats": STATS, "GET /assistant/etat": ETAT, "GET /expert/dossiers": [] });
    rendre(<App />);
    await screen.findByText("Questions posées");
    const boutons = screen.getAllByRole("button", { name: "Voir les chiffres" });
    expect(boutons.length).toBeGreaterThanOrEqual(5);
    await userEvent.click(boutons[0]);
    expect(screen.getByRole("table")).toBeInTheDocument();
  });

  it("un expert ne voit ni le tableau de bord ni les comptes", async () => {
    fauxBackend({ ...connecte(EXPERT as never), "GET /expert/dossiers": [] });
    rendre(<App />);
    expect(await screen.findByRole("heading", { name: "File de l'expert", level: 1 })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Comptes/ })).toBeNull();
    expect(screen.queryByRole("link", { name: /Tableau de bord/ })).toBeNull();
    expect(screen.getAllByRole("link", { name: /Documents/ }).length).toBeGreaterThan(0);
  });
});
