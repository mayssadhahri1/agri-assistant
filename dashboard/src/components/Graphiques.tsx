// Graphiques simples et lisibles : barres horizontales (une série) et barre de répartition.
// Règles : barres fines aux bouts arrondis, valeurs écrites à côté, couleurs dans un ordre fixe, survol avec détail,
// et pour chaque graphique une vue « tableau des chiffres » (accessibilité), choisie par PanneauGraphique.
import { useLangue } from "../lib/i18n";

export interface Ligne {
  label: string;
  valeur: number;
  detail?: string;
}

function AucuneDonnee() {
  const { t } = useLangue();
  return <p className="py-8 text-center text-[13px] text-encre-3">{t("aucune_donnee")}</p>;
}

/** Barres horizontales d'une seule série (classement : maladies, cultures, rôles…). */
export function BarresH({ lignes, couleur = "var(--serie-1)", format = (v: number) => String(v), titreTableau, tableau }:
  { lignes: Ligne[]; couleur?: string; format?: (v: number) => string; titreTableau: string; tableau?: boolean }) {
  const max = Math.max(1, ...lignes.map((l) => l.valeur));
  if (!lignes.length) return <AucuneDonnee />;
  if (tableau) return <TableauChiffres titre={titreTableau} lignes={lignes} format={format} />;
  return (
    <ul className="space-y-3.5">
      {lignes.map((l) => (
        <li key={l.label} className="group" title={l.detail ?? `${l.label} : ${format(l.valeur)}`}>
          <div className="mb-1.5 flex items-baseline justify-between gap-3 text-[13.5px]">
            <span className="truncate" dir="auto">{l.label}</span>
            <span className="chiffres shrink-0 font-medium">{format(l.valeur)}</span>
          </div>
          <div className="h-1.5 rounded-full bg-surface-2">
            <div className="h-1.5 rounded-full transition-[width] duration-500 group-hover:brightness-110"
              style={{ width: `${(l.valeur / max) * 100}%`, background: couleur, minWidth: l.valeur ? 4 : 0 }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

/** Répartition d'un total en quelques parts (2 à 4) : une barre segmentée + légende avec valeurs. */
export function Repartition({ parts, titreTableau, tableau }:
  { parts: { label: string; valeur: number; couleur: string }[]; titreTableau: string; tableau?: boolean }) {
  const { langue } = useLangue();
  const total = parts.reduce((s, p) => s + p.valeur, 0);
  if (!total) return <AucuneDonnee />;
  const pct = (v: number) => Math.round((v / total) * 100);
  const n = (v: number) => new Intl.NumberFormat(langue === "ar" ? "ar-TN" : "fr-FR").format(v);
  if (tableau) {
    return <TableauChiffres titre={titreTableau} lignes={parts.map((p) => ({ label: p.label, valeur: p.valeur }))}
      format={(v) => `${n(v)} (${pct(v)} %)`} />;
  }
  return (
    <div>
      <div className="flex h-2.5 gap-[2px]" role="img" aria-label={parts.map((p) => `${p.label} ${pct(p.valeur)} %`).join(", ")}>
        {parts.filter((p) => p.valeur).map((p) => (
          <div key={p.label} title={`${p.label} : ${n(p.valeur)} (${pct(p.valeur)} %)`}
            style={{ flexGrow: p.valeur, background: p.couleur }} className="rounded-[3px]" />
        ))}
      </div>
      <dl className="mt-4 space-y-2 text-[13.5px]">
        {parts.map((p) => (
          <div key={p.label} className="flex items-center gap-2.5">
            <span className="size-2 rounded-[2px]" style={{ background: p.couleur }} aria-hidden />
            <dt className="flex-1 text-encre-2">{p.label}</dt>
            <dd className="chiffres font-medium">{n(p.valeur)}</dd>
            <dd className="chiffres w-12 whitespace-nowrap text-end text-encre-3">{pct(p.valeur)} %</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function TableauChiffres({ titre, lignes, format }: { titre: string; lignes: Ligne[]; format: (v: number) => string }) {
  return (
    <table className="w-full text-[13.5px]">
      <caption className="sr-only">{titre}</caption>
      <tbody>
        {lignes.map((l) => (
          <tr key={l.label} className="border-b border-trait last:border-0">
            <th scope="row" className="py-2 text-start font-normal" dir="auto">{l.label}</th>
            <td className="chiffres py-2 text-end font-medium">{format(l.valeur)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
