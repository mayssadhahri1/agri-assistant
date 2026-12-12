// Élément central du tableau de bord : la chaîne d'outils de l'agent LangGraph, dessinée comme un schéma
// (historique → météo → maladie → documents → VLM). Sous chaque étape : appels, durée moyenne, échecs.
import { BookOpen, Bot, CloudSun, History, Leaf, type LucideIcon } from "lucide-react";
import { duree, nombre } from "../lib/format";
import { useLangue, type Cle } from "../lib/i18n";
import type { Stats } from "../lib/types";
import { cx } from "./ui";

const ETAPES: { outil: string; cle: Cle; icone: LucideIcon; condition?: Cle }[] = [
  { outil: "historique", cle: "outil_historique", icone: History },
  { outil: "meteo", cle: "outil_meteo", icone: CloudSun, condition: "si_gps" },
  { outil: "maladie", cle: "outil_maladie", icone: Leaf, condition: "si_meteo_photo" },
  { outil: "rag", cle: "outil_rag", icone: BookOpen },
  { outil: "vlm", cle: "outil_vlm", icone: Bot },
];

export default function ChaineAgent({ outils }: { outils: Stats["assistant"]["outils"] }) {
  const { t, langue } = useLangue();
  const parOutil = Object.fromEntries(outils.map((o) => [o.outil, o]));
  const total = outils.reduce((s, o) => s + (o.duree_moyenne_ms ?? 0), 0);

  return (
    <div>
      <ol className="relative grid gap-y-6 sm:grid-cols-2 lg:grid-cols-5" aria-label={t("chaine_titre")}>
        {ETAPES.map(({ outil, cle, icone: Icone, condition }, i) => {
          const o = parOutil[outil];
          const appels = o?.appels ?? 0;
          const echecs = o?.echecs ?? 0;
          return (
            <li key={outil} className="relative pe-4">
              {/* Trait vers l'étape suivante : plein si l'étape est toujours lancée, pointillé si elle est conditionnelle */}
              {i < ETAPES.length - 1 && (
                <span aria-hidden className={cx("absolute top-[19px] hidden h-0 border-t-[1.5px] lg:block",
                  "start-12 end-2", ETAPES[i + 1].condition ? "border-dashed border-trait-fort" : "border-encre-3/50")} />
              )}
              <span className={cx("relative z-10 grid size-10 place-items-center rounded-full border-[1.5px] bg-surface",
                !appels ? "border-trait-fort text-encre-3" : echecs ? "border-critique text-critique" : "border-olive text-olive")}>
                <Icone className="size-[18px]" strokeWidth={1.75} aria-hidden />
              </span>
              <div className="mt-3 text-[13.5px] font-semibold">{t(cle)}</div>
              {condition && <div className="text-[12px] text-encre-3">{t(condition)}</div>}
              {appels ? (
                <dl className="mt-3 space-y-0.5 text-[13px]">
                  <div className="flex items-baseline gap-1.5">
                    <dt className="sr-only">{t("appels")}</dt>
                    <dd className="chiffres text-[22px] font-semibold leading-tight tracking-[-0.01em]">{nombre(appels, langue)}</dd>
                    <span className="text-encre-2" aria-hidden>{t("appels")}</span>
                  </div>
                  <div className="flex gap-1.5 text-encre-2">
                    <dt>{t("en_moyenne")}</dt>
                    <dd className="chiffres font-medium text-encre">{duree(o?.duree_moyenne_ms)}</dd>
                  </div>
                  <div className="flex gap-1.5 text-encre-2">
                    <dt>{t("echecs")}</dt>
                    <dd className={cx("chiffres font-medium", echecs ? "text-critique" : "text-encre")}>
                      {nombre(echecs, langue)}{echecs ? ` (${Math.round((echecs / appels) * 100)} %)` : ""}
                    </dd>
                  </div>
                </dl>
              ) : (
                <p className="mt-3 text-[13px] text-encre-3">{t("jamais_utilise")}</p>
              )}
            </li>
          );
        })}
      </ol>
      <div className="mt-6 flex items-center justify-between border-t border-trait pt-4 text-[13px] text-encre-2">
        <span>{t("temps_chaine")}</span>
        <span className="chiffres font-medium text-encre">{total ? duree(total) : "—"}</span>
      </div>
    </div>
  );
}
