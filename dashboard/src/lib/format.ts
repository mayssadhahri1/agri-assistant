// Mise en forme des nombres, dates et durées (fr ou ar).
export function nombre(n: number | null | undefined, langue = "fr"): string {
  if (n === null || n === undefined) return "—";
  return new Intl.NumberFormat(langue === "ar" ? "ar-TN" : "fr-FR").format(n);
}

export function pourcent(n: number | null | undefined, langue = "fr"): string {
  if (n === null || n === undefined) return "—";
  return new Intl.NumberFormat(langue === "ar" ? "ar-TN" : "fr-FR", { maximumFractionDigits: 0 }).format(n) + " %";
}

export function duree(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  const s = ms / 1000;
  if (s < 60) return `${s.toFixed(s < 10 ? 1 : 0)} s`;
  return `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`;
}

export function date(iso: string | null | undefined, langue = "fr"): string {
  if (!iso) return "—";
  return new Intl.DateTimeFormat(langue === "ar" ? "ar-TN" : "fr-FR", {
    day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
  }).format(new Date(iso));
}

/** « il y a 3 h », « il y a 2 j » */
export function ilYA(iso: string, langue = "fr"): string {
  const ecart = (Date.now() - new Date(iso).getTime()) / 1000;
  const rtf = new Intl.RelativeTimeFormat(langue === "ar" ? "ar" : "fr", { numeric: "auto" });
  if (ecart < 3600) return rtf.format(-Math.max(1, Math.round(ecart / 60)), "minute");
  if (ecart < 86400) return rtf.format(-Math.round(ecart / 3600), "hour");
  return rtf.format(-Math.round(ecart / 86400), "day");
}

/** « mars 2019 » */
export function mois(iso: string | null | undefined, langue = "fr"): string {
  if (!iso) return "—";
  return new Intl.DateTimeFormat(langue === "ar" ? "ar-TN" : "fr-FR", { month: "long", year: "numeric" }).format(new Date(iso));
}

/** « 13 déc. 2026 » (sans l'heure) */
export function jour(iso: string | null | undefined, langue = "fr"): string {
  if (!iso) return "—";
  return new Intl.DateTimeFormat(langue === "ar" ? "ar-TN" : "fr-FR", { day: "numeric", month: "short", year: "numeric" })
    .format(new Date(iso));
}
