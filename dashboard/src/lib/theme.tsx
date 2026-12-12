// Thème clair / sombre : la classe « dark » sur <html>, choisie par l'utilisateur ou par le système.
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

type Theme = "clair" | "sombre";
const Ctx = createContext<{ theme: Theme; basculer: () => void } | null>(null);

function themeDepart(): Theme {
  try {
    const garde = localStorage.getItem("agri.theme");
    if (garde === "clair" || garde === "sombre") return garde;
  } catch {
    /* rien */
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "sombre" : "clair";
}

export function FournisseurTheme({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(themeDepart);
  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "sombre");
    document.documentElement.dataset.theme = theme === "sombre" ? "dark" : "light";
    try {
      localStorage.setItem("agri.theme", theme);
    } catch {
      /* rien */
    }
  }, [theme]);
  return (
    <Ctx.Provider value={{ theme, basculer: () => setTheme((t) => (t === "clair" ? "sombre" : "clair")) }}>
      {children}
    </Ctx.Provider>
  );
}

export function useTheme() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useTheme hors de FournisseurTheme");
  return c;
}
