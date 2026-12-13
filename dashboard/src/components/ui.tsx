// Composants communs : boutons, badges, panneaux, fenêtres, champs, onglets, messages.
import { AlertTriangle, BarChart3, CheckCircle2, Clock, Loader2, MoreHorizontal, Table2, X, XCircle, type LucideIcon } from "lucide-react";
import { useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { useLangue } from "../lib/i18n";

export function cx(...classes: (string | false | null | undefined)[]) {
  return classes.filter(Boolean).join(" ");
}

type Variante = "principal" | "secondaire" | "discret" | "danger";

export function Bouton({ variante = "secondaire", petit, chargement, children, className, ...props }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variante?: Variante; petit?: boolean; chargement?: boolean }) {
  const styles: Record<Variante, string> = {
    principal: "bg-olive text-white shadow-panneau hover:bg-olive-fonce dark:text-fond",
    secondaire: "bg-surface text-encre border border-trait-fort shadow-panneau hover:bg-surface-2",
    discret: "text-encre-2 hover:text-encre hover:bg-surface-2",
    danger: "bg-surface text-critique border border-trait-fort hover:border-critique/60 hover:bg-critique-pale",
  };
  return (
    <button
      {...props}
      disabled={props.disabled || chargement}
      className={cx(
        "inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition-colors",
        "disabled:cursor-not-allowed disabled:opacity-45 whitespace-nowrap",
        petit ? "h-7.5 px-2.5 text-[13px]" : "h-9 px-3.5 text-[13.5px]",
        styles[variante], className,
      )}
    >
      {chargement && <Loader2 className="size-3.5 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

type Ton = "bon" | "attention" | "critique" | "neutre" | "info";

/** Badge d'état : couleur + icône + texte (jamais la couleur seule). */
export function Badge({ ton, children, icone = true }: { ton: Ton; children: ReactNode; icone?: boolean }) {
  const styles: Record<Ton, string> = {
    bon: "bg-bon-pale text-bon",
    attention: "bg-attention-pale text-attention",
    critique: "bg-critique-pale text-critique",
    neutre: "bg-surface-2 text-encre-2",
    info: "bg-bleu-pale text-bleu",
  };
  const Icone = { bon: CheckCircle2, attention: Clock, critique: XCircle, neutre: null, info: null }[ton];
  return (
    <span className={cx("inline-flex items-center gap-1 whitespace-nowrap rounded px-1.5 py-[3px] text-[12px] font-medium leading-none", styles[ton])}>
      {icone && Icone && <Icone className="size-3" aria-hidden />}
      {children}
    </span>
  );
}

export function tonStatut(statut: string): Ton {
  if (["valide", "indexe", "corrige"].includes(statut)) return "bon";
  if (["en_attente"].includes(statut)) return "attention";
  if (["refuse", "rejete", "erreur"].includes(statut)) return "critique";
  return "neutre";
}

export function Panneau({ titre, sousTitre, action, children, className, corps = "p-5" }:
  { titre?: ReactNode; sousTitre?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; corps?: string }) {
  return (
    <section className={cx("rounded-[10px] border border-trait bg-surface shadow-panneau", className)}>
      {(titre || action) && (
        <header className="flex items-start justify-between gap-3 px-5 pt-4">
          <div className="min-w-0">
            {titre && <h2 className="text-[14px] font-semibold">{titre}</h2>}
            {sousTitre && <p className="mt-0.5 text-[13px] text-encre-2">{sousTitre}</p>}
          </div>
          {action}
        </header>
      )}
      <div className={corps}>{children}</div>
    </section>
  );
}

/** Panneau de graphique : un bouton dans l'en-tête bascule entre le graphique et le tableau des chiffres. */
export function PanneauGraphique({ titre, sousTitre, action, children, className }:
  { titre: string; sousTitre?: ReactNode; action?: ReactNode; className?: string; children: (tableau: boolean) => ReactNode }) {
  const { t } = useLangue();
  const [tableau, setTableau] = useState(false);
  return (
    <Panneau titre={titre} sousTitre={sousTitre} className={className} action={
      <div className="flex shrink-0 items-center gap-2">
        {action}
        <button onClick={() => setTableau(!tableau)} aria-pressed={tableau}
          aria-label={tableau ? t("voir_graphique") : t("voir_tableau")} title={tableau ? t("voir_graphique") : t("voir_tableau")}
          className="grid size-7 place-items-center rounded-md text-encre-3 hover:bg-surface-2 hover:text-encre">
          {tableau ? <BarChart3 className="size-4" aria-hidden /> : <Table2 className="size-4" aria-hidden />}
        </button>
      </div>}>
      {children(tableau)}
    </Panneau>
  );
}

export function EnTete({ titre, sousTitre, actions }: { titre: string; sousTitre?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.015em]">{titre}</h1>
        {sousTitre && <p className="mt-1.5 text-encre-2">{sousTitre}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Chargement({ plein }: { plein?: boolean }) {
  const { t } = useLangue();
  return (
    <div className={cx("flex items-center justify-center gap-2 text-encre-2", plein ? "h-screen" : "py-16")} role="status">
      <Loader2 className="size-4 animate-spin" aria-hidden />
      {t("chargement")}
    </div>
  );
}

export function Erreur({ message, reessayer }: { message: string; reessayer?: () => void }) {
  const { t } = useLangue();
  return (
    <div role="alert" className="flex items-start gap-3 rounded-md border border-critique/25 bg-critique-pale px-3.5 py-3 text-[13.5px] text-critique">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div className="flex-1">{message}</div>
      {reessayer && <Bouton petit variante="secondaire" onClick={reessayer}>{t("reessayer")}</Bouton>}
    </div>
  );
}

export function Vide({ children, action, icone }: { children: ReactNode; action?: ReactNode; icone?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 px-6 py-16 text-center text-encre-2">
      {icone && <div className="grid size-10 place-items-center rounded-full bg-surface-2 text-encre-3">{icone}</div>}
      <p className="max-w-sm">{children}</p>
      {action}
    </div>
  );
}

/** Fenêtre (dialog natif : focus et touche Échap gérés par le navigateur). */
export function Fenetre({ ouverte, titre, fermer, children, large }:
  { ouverte: boolean; titre: string; fermer: () => void; children: ReactNode; large?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  const { t } = useLangue();
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (ouverte && !d.open) d.showModal?.();
    if (!ouverte && d.open) d.close?.();
  }, [ouverte]);
  return (
    <dialog ref={ref} onClose={fermer} onCancel={fermer}
      className={cx("m-auto w-[calc(100%-2rem)] rounded-xl border border-trait bg-surface p-0 text-encre shadow-2xl",
        "backdrop:bg-[#0c120e]/45 backdrop:backdrop-blur-[2px]", large ? "max-w-2xl" : "max-w-lg")}>
      {ouverte && (
        <div>
          <header className="flex items-center justify-between px-6 pt-5">
            <h2 className="text-[17px] font-semibold">{titre}</h2>
            <button onClick={fermer} className="rounded-md p-1 text-encre-3 hover:bg-surface-2 hover:text-encre" aria-label={t("fermer")}>
              <X className="size-[18px]" />
            </button>
          </header>
          <div className="px-6 pb-6 pt-4">{children}</div>
        </div>
      )}
    </dialog>
  );
}

export function Champ({ label, children, aide }: { label: string; children: ReactNode; aide?: string }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[13px] font-medium">{label}</span>
      {children}
      {aide && <span className="mt-1.5 block text-[12px] text-encre-2">{aide}</span>}
    </label>
  );
}

export const classeSaisie =
  "w-full rounded-md border border-trait-fort bg-surface px-3 py-2 text-[14px] text-encre placeholder:text-encre-3 " +
  "transition-colors focus:border-bleu focus:outline-none focus:ring-[3px] focus:ring-bleu/15";

/** Onglets de filtre (statut…), soulignés, avec compteur. */
export function Onglets<T extends string>({ valeur, choix, changer }:
  { valeur: T; choix: { valeur: T; label: string; nombre?: number }[]; changer: (v: T) => void }) {
  return (
    <div role="tablist" className="flex flex-wrap gap-x-5 border-b border-trait">
      {choix.map((c) => (
        <button key={c.valeur} role="tab" aria-selected={valeur === c.valeur} onClick={() => changer(c.valeur)}
          className={cx("-mb-px flex items-center gap-1.5 border-b-2 pb-2.5 pt-1 text-[13.5px] font-medium transition-colors",
            valeur === c.valeur ? "border-encre text-encre" : "border-transparent text-encre-2 hover:text-encre")}>
          {c.label}
          {c.nombre !== undefined && (
            <span className={cx("chiffres rounded px-1.5 text-[12px] leading-5",
              valeur === c.valeur ? "bg-encre text-surface" : "bg-surface-2 text-encre-2")}>{c.nombre}</span>
          )}
        </button>
      ))}
    </div>
  );
}

/** Initiales d'une personne dans un cercle (couleur stable selon le nom). */
export function Avatar({ nom, petit }: { nom: string; petit?: boolean }) {
  const teintes = ["#3f5f26", "#1f5aa6", "#8a5a14", "#6b4c8a", "#1f7a6d", "#9b3d3d"];
  const somme = [...nom].reduce((s, c) => s + c.charCodeAt(0), 0);
  const initiales = nom.split(/\s+/).filter(Boolean).slice(0, 2).map((m) => m[0]).join("").toUpperCase();
  return (
    <span aria-hidden className={cx("grid shrink-0 place-items-center rounded-full font-semibold text-white",
      petit ? "size-7 text-[11px]" : "size-8 text-[12px]")} style={{ background: teintes[somme % teintes.length] }}>
      {initiales}
    </span>
  );
}

/** Petit message de confirmation en bas de l'écran. */
export function Notification({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <div role="status" className="fixed bottom-6 start-1/2 z-50 flex -translate-x-1/2 items-center gap-2 rounded-lg bg-nav px-4 py-2.5 text-[13.5px] text-nav-actif shadow-xl rtl:translate-x-1/2">
      <CheckCircle2 className="size-4 text-nav-accent" aria-hidden />
      {message}
    </div>
  );
}

/** Menu « ⋯ » d'une ligne : quelques actions, la dernière peut être dangereuse (en rouge). */
export function MenuActions({ label, actions }:
  { label: string; actions: { label: string; icone: LucideIcon; onClick: () => void; danger?: boolean }[] }) {
  const [ouvert, setOuvert] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ouvert) return;
    const fermer = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOuvert(false);
    };
    document.addEventListener("mousedown", fermer);
    document.addEventListener("keydown", fermer);
    return () => { document.removeEventListener("mousedown", fermer); document.removeEventListener("keydown", fermer); };
  }, [ouvert]);
  return (
    <div ref={ref} className="relative">
      <button onClick={() => setOuvert(!ouvert)} aria-label={label} aria-haspopup="menu" aria-expanded={ouvert}
        className="grid size-7.5 place-items-center rounded-md text-encre-2 hover:bg-surface-2 hover:text-encre">
        <MoreHorizontal className="size-4" aria-hidden />
      </button>
      {ouvert && (
        <div role="menu" className="absolute end-0 top-full z-20 mt-1 min-w-48 rounded-lg border border-trait bg-surface p-1 shadow-xl">
          {actions.map(({ label: l, icone: Icone, onClick, danger }, i) => (
            <button key={l} role="menuitem" onClick={() => { setOuvert(false); onClick(); }}
              className={cx("flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-start text-[13.5px]",
                danger ? "text-critique hover:bg-critique-pale" : "hover:bg-surface-2",
                danger && i > 0 && "mt-1 border-t border-trait pt-2")}>
              <Icone className="size-4" aria-hidden />{l}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** Fenêtre de confirmation d'une suppression : explique ce qui sera effacé. */
export function Confirmation({ ouverte, titre, texte, conseil, confirmer, annuler, enCours, erreur, motCle }:
  { ouverte: boolean; titre: string; texte: string; conseil?: string; confirmer: () => void; annuler: () => void;
    enCours?: boolean; erreur?: string | null; motCle?: string }) {
  const { t } = useLangue();
  const [saisie, setSaisie] = useState("");
  useEffect(() => { if (!ouverte) setSaisie(""); }, [ouverte]);
  const pret = !motCle || saisie.trim() === motCle;
  return (
    <Fenetre ouverte={ouverte} titre={titre} fermer={annuler}>
      <div className="flex gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-full bg-critique-pale text-critique">
          <AlertTriangle className="size-[18px]" aria-hidden />
        </span>
        <div className="space-y-2 text-[14px]">
          <p>{texte}</p>
          {conseil && <p className="text-encre-2">{conseil}</p>}
        </div>
      </div>
      {motCle && (
        <label className="mt-5 block">
          <span className="mb-1.5 block text-[13px] font-medium">{t("cp_supprimer_confirmer")} : <strong>{motCle}</strong></span>
          <input className={classeSaisie} value={saisie} onChange={(e) => setSaisie(e.target.value)} autoComplete="off" />
        </label>
      )}
      {erreur && <div className="mt-4"><Erreur message={erreur} /></div>}
      <div className="mt-6 flex justify-end gap-2">
        <Bouton variante="discret" onClick={annuler}>{t("annuler")}</Bouton>
        <button onClick={confirmer} disabled={!pret || enCours}
          className="inline-flex h-9 items-center gap-1.5 rounded-md bg-critique px-3.5 text-[13.5px] font-medium text-white hover:brightness-95 disabled:opacity-45 dark:text-fond">
          {enCours && <Loader2 className="size-3.5 animate-spin" aria-hidden />}{t("supprimer_definitivement")}
        </button>
      </div>
    </Fenetre>
  );
}
