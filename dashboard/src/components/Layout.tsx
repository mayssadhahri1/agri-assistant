// Mise en page : menu latéral sombre (à droite en arabe), barre du haut sur téléphone, contenu.
import { useQuery } from "@tanstack/react-query";
import { Activity, BookOpen, Cpu, LayoutDashboard, LogOut, MapPinned, Menu, MessagesSquare, Moon, Stethoscope, Sun, Users, X } from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useLangue } from "../lib/i18n";
import { useTheme } from "../lib/theme";
import type { Dossier } from "../lib/types";
import { Avatar, cx } from "./ui";

interface Lien { vers: string; icone: typeof Users; label: string; compteur?: number }

export default function Layout() {
  const { utilisateur, deconnecter } = useAuth();
  const { t, tv, changer } = useLangue();
  const { theme, basculer } = useTheme();
  const [menuOuvert, setMenuOuvert] = useState(false);
  const admin = utilisateur?.role === "admin";
  // Nombre de dossiers en attente : affiché à côté de « File de l'expert »
  const enAttente = useQuery({
    queryKey: ["dossiers", "en_attente"],
    queryFn: () => api<Dossier[]>("/expert/dossiers?statut=en_attente"),
    refetchInterval: 60_000,
  });

  const groupes: { titre: string; liens: Lien[] }[] = [
    ...(admin ? [{ titre: t("nav_pilotage"), liens: [
      { vers: "/", icone: LayoutDashboard, label: t("nav_tableau") },
      { vers: "/comptes", icone: Users, label: t("nav_comptes") },
      { vers: "/parcelles", icone: MapPinned, label: t("nav_parcelles") },
      { vers: "/conversations", icone: MessagesSquare, label: t("nav_conversations") },
    ] }] : []),
    { titre: t("nav_connaissances"), liens: [
      { vers: "/expert", icone: Stethoscope, label: t("nav_expert"), compteur: enAttente.data?.length },
      { vers: "/documents", icone: BookOpen, label: t("nav_documents") },
    ] },
    ...(admin ? [{ titre: t("nav_systeme"), liens: [
      { vers: "/journal", icone: Activity, label: t("nav_journal") },
      { vers: "/assistant", icone: Cpu, label: t("nav_assistant") },
    ] }] : []),
  ];

  const boutonBas = "grid size-8 place-items-center rounded-md text-nav-texte transition-colors hover:bg-white/8 hover:text-nav-actif";

  const menu = (
    <nav className="flex h-full flex-col bg-nav text-nav-texte" aria-label="Navigation principale">
      <div className="flex items-center gap-3 px-5 pb-6 pt-6">
        <img src="/olivier.svg" alt="" className="size-9" />
        <div className="leading-tight">
          <div className="text-[15px] font-semibold text-nav-actif">{t("app_nom")}</div>
          <div className="text-[12px] text-nav-texte/80">{t("app_role")}</div>
        </div>
      </div>

      <div className="defilement flex-1 space-y-6 overflow-y-auto px-3">
        {groupes.map((g) => (
          <div key={g.titre}>
            <div className="mb-1.5 px-3 text-[11.5px] font-medium text-nav-texte/60">{g.titre}</div>
            <ul className="space-y-0.5">
              {g.liens.map(({ vers, icone: Icone, label, compteur }) => (
                <li key={vers}>
                  <NavLink to={vers} end onClick={() => setMenuOuvert(false)}
                    className={({ isActive }) => cx(
                      "relative flex items-center gap-3 rounded-md px-3 py-2 text-[13.5px] font-medium transition-colors",
                      isActive ? "bg-white/[0.07] text-nav-actif before:absolute before:inset-y-2 before:start-0 before:w-[3px] before:rounded-full before:bg-nav-accent"
                        : "hover:bg-white/[0.04] hover:text-nav-actif")}>
                    <Icone className="size-[17px]" strokeWidth={1.75} aria-hidden />
                    <span className="flex-1">{label}</span>
                    {!!compteur && (
                      <span className="chiffres min-w-5 rounded bg-[#f2a600] px-1.5 text-center text-[11.5px] font-semibold leading-5 text-[#2a1d00]"
                        aria-label={`${compteur} ${t("s_en_attente")}`}>{compteur}</span>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>

      <div className="border-t border-white/[0.07] p-3">
        <div className="flex items-center gap-3 rounded-md px-2 py-2">
          <Avatar nom={utilisateur?.nom ?? "?"} />
          <div className="min-w-0 flex-1 leading-tight">
            <div className="truncate text-[13.5px] font-medium text-nav-actif">{utilisateur?.nom}</div>
            <div className="text-[12px]">{tv("r", utilisateur?.role)}</div>
          </div>
        </div>
        <div className="mt-1 flex items-center gap-1 px-1">
          <button onClick={changer} className={cx(boutonBas, "w-auto px-2.5 text-[13px] font-medium")}>{t("langue_autre")}</button>
          <button onClick={basculer} className={boutonBas}
            aria-label={theme === "clair" ? t("theme_sombre") : t("theme_clair")} title={theme === "clair" ? t("theme_sombre") : t("theme_clair")}>
            {theme === "clair" ? <Moon className="size-4" aria-hidden /> : <Sun className="size-4" aria-hidden />}
          </button>
          <button onClick={deconnecter} className={cx(boutonBas, "ms-auto hover:text-[#f3a29f]")}
            aria-label={t("deconnexion")} title={t("deconnexion")}>
            <LogOut className="size-4 rtl:-scale-x-100" aria-hidden />
          </button>
        </div>
      </div>
    </nav>
  );

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[252px_1fr]">
      {/* Menu fixe sur grand écran */}
      <div className="hidden bg-nav lg:block">
        <aside className="sticky top-0 h-screen">{menu}</aside>
      </div>

      {/* Barre du haut + menu tiroir sur téléphone */}
      <div className="sticky top-0 z-30 flex items-center gap-3 bg-nav px-4 py-3 text-nav-actif lg:hidden">
        <button onClick={() => setMenuOuvert(true)} aria-label="Menu" className="rounded-md p-1 hover:bg-white/10">
          <Menu className="size-5" />
        </button>
        <img src="/olivier.svg" alt="" className="size-7" />
        <span className="font-semibold">{t("app_nom")}</span>
      </div>
      {menuOuvert && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/50" onClick={() => setMenuOuvert(false)} />
          <aside className="absolute inset-y-0 start-0 w-72 shadow-2xl">
            <button onClick={() => setMenuOuvert(false)} className="absolute end-3 top-6 z-10 rounded-md p-1 text-nav-texte hover:bg-white/10"
              aria-label={t("fermer")}><X className="size-5" /></button>
            {menu}
          </aside>
        </div>
      )}

      <main className="mx-auto w-full max-w-[1320px] px-4 py-7 sm:px-8 lg:px-12 lg:py-10">
        <Outlet />
      </main>
    </div>
  );
}
