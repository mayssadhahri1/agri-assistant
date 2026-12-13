// F8 « suivi des performances » : chaque outil lancé par l'agent, avec sa durée et son résultat.
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Chargement, cx, EnTete, Erreur, Onglets, Vide } from "../components/ui";
import { api, texteErreur } from "../lib/api";
import { date, duree } from "../lib/format";
import { useLangue, type Cle } from "../lib/i18n";
import type { Trace } from "../lib/types";

const OUTILS = ["historique", "meteo", "maladie", "rag", "vlm"] as const;

export default function Journal() {
  const { t, langue } = useLangue();
  const [outil, setOutil] = useState<string>("tous");
  const [echecs, setEchecs] = useState(false);
  const parametres = new URLSearchParams({ ...(outil !== "tous" && { outil }), ...(echecs && { echecs: "true" }) });
  const journal = useQuery({
    queryKey: ["journal", outil, echecs],
    queryFn: () => api<Trace[]>(`/admin/journal?${parametres}`),
    refetchInterval: 30_000,
  });

  return (
    <>
      <EnTete titre={t("jl_titre")} sousTitre={t("jl_sous_titre")} />
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <Onglets valeur={outil} changer={setOutil} choix={[
          { valeur: "tous", label: t("jl_tous_outils") },
          ...OUTILS.map((o) => ({ valeur: o, label: t(`outil_${o}` as Cle) })),
        ]} />
        <label className="mb-2 inline-flex cursor-pointer items-center gap-2 text-[13.5px]">
          <input type="checkbox" checked={echecs} onChange={(e) => setEchecs(e.target.checked)} className="size-4 accent-[var(--critique)]" />
          {t("jl_echecs")}
        </label>
      </div>

      <div className="overflow-hidden rounded-[10px] border border-trait bg-surface shadow-panneau">
        {journal.isPending ? <Chargement /> : journal.isError ? (
          <div className="p-4"><Erreur message={texteErreur(journal.error)} reessayer={() => journal.refetch()} /></div>
        ) : !journal.data.length ? <Vide>{t("jl_vide")}</Vide> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-trait text-[12.5px] text-encre-2">
                <tr>
                  <th className="px-5 py-3 text-start font-medium">{t("jl_heure")}</th>
                  <th className="px-5 py-3 text-start font-medium">{t("jl_outil")}</th>
                  <th className="px-5 py-3 text-start font-medium">{t("jl_resultat")}</th>
                  <th className="px-5 py-3 text-end font-medium">{t("jl_duree")}</th>
                  <th className="px-5 py-3 text-start font-medium">{t("jl_question")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-trait">
                {journal.data.map((tr) => (
                  <tr key={tr.id} className={cx("align-top transition-colors hover:bg-surface-2/60", !tr.succes && "bg-critique-pale/40")}>
                    <td className="chiffres px-5 py-3 whitespace-nowrap text-encre-2">{date(tr.created_at, langue)}</td>
                    <td className="px-5 py-3 whitespace-nowrap">
                      <span className="inline-flex items-center gap-1.5 font-medium">
                        {tr.succes ? <CheckCircle2 className="size-4 text-bon" aria-label={t("reussi")} />
                          : <AlertTriangle className="size-4 text-critique" aria-label={t("echoue")} />}
                        {t(`outil_${tr.outil}` as Cle)}
                      </span>
                    </td>
                    <td className="max-w-md px-5 py-3">
                      <p className={cx("line-clamp-2", !tr.succes && "text-critique")} dir="auto" title={tr.sortie ?? ""}>{tr.sortie ?? "—"}</p>
                      {tr.entree && <p className="mt-0.5 line-clamp-1 text-[12px] text-encre-3" dir="auto" title={tr.entree}>{tr.entree}</p>}
                    </td>
                    <td className={cx("chiffres px-5 py-3 text-end whitespace-nowrap", (tr.duree_ms ?? 0) > 20000 && "font-semibold text-attention")}>
                      {duree(tr.duree_ms)}
                    </td>
                    <td className="max-w-xs px-5 py-3">
                      <Link to={`/conversations?q=${encodeURIComponent(tr.question ?? "")}`} className="line-clamp-2 text-bleu hover:underline" dir="auto">
                        {tr.question ?? "—"}
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}
