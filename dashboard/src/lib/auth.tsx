// Connexion : jeton JWT gardé dans le navigateur, utilisateur courant, déconnexion automatique (401).
import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, ecrireJeton, ErreurApi, lireJeton, quandDeconnecte } from "./api";
import type { Jeton, Utilisateur } from "./types";

interface ContexteAuth {
  utilisateur: Utilisateur | null;
  pret: boolean;
  connecter: (identifiant: string, motDePasse: string) => Promise<void>;
  deconnecter: () => void;
}

const Ctx = createContext<ContexteAuth | null>(null);

export const ROLES_AUTORISES = ["admin", "expert"] as const;

export function FournisseurAuth({ children }: { children: ReactNode }) {
  const [utilisateur, setUtilisateur] = useState<Utilisateur | null>(null);
  const [pret, setPret] = useState(false);
  const client = useQueryClient();

  const deconnecter = useCallback(() => {
    ecrireJeton(null);
    setUtilisateur(null);
    client.clear();
  }, [client]);

  useEffect(() => {
    quandDeconnecte(deconnecter);
    if (!lireJeton()) {
      setPret(true);
      return;
    }
    api<Utilisateur>("/auth/me")
      .then((u) => setUtilisateur(ROLES_AUTORISES.includes(u.role as "admin") ? u : null))
      .catch(() => ecrireJeton(null))
      .finally(() => setPret(true));
  }, [deconnecter]);

  const connecter = async (identifiant: string, motDePasse: string) => {
    const r = await api<Jeton>("/auth/login/json", {
      method: "POST",
      body: JSON.stringify({ identifiant, password: motDePasse }),
    });
    if (!ROLES_AUTORISES.includes(r.user.role as "admin")) {
      throw new ErreurApi(403, "role_agriculteur");
    }
    ecrireJeton(r.access_token);
    setUtilisateur(r.user);
  };

  return <Ctx.Provider value={{ utilisateur, pret, connecter, deconnecter }}>{children}</Ctx.Provider>;
}

export function useAuth(): ContexteAuth {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth hors de FournisseurAuth");
  return c;
}
