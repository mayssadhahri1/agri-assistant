// F5 / F8 : toutes les parcelles déclarées par les agriculteurs, avec leur activité.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MapPin, Search, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Avatar, Badge, Chargement, Confirmation, classeSaisie, EnTete, Erreur, MenuActions, Notification, Onglets, Vide } from "../components/ui";
import { api, texteErreur } from "../lib/api";
import { ilYA, mois, nombre } from "../lib/format";
import { useLangue } from "../lib/i18n";
import type { ParcelleAdmin } from "../lib/types";
import { useNotification } from "../lib/useNotification";

const CULTURES = ["olivier", "tomate", "ble", "agrumes", "palmier_dattier", "autre"] as const;

export default function Parcelles() {
  const { t, tv, langue } = useLangue();
  const client = useQueryClient();
  const { message, notifier } = useNotification();
  const [culture, setCulture] = useState<string>("toutes");
  const [recherche, setRecherche] = useState("");
  const [aSupprimer, setASupprimer] = useState<ParcelleAdmin | null>(null);

  const parcelles = useQuery({ queryKey: ["admin-parcelles"], queryFn: () => api<ParcelleAdmin[]>("/admin/parcelles") });
  const suppression = useMutation({
    mutationFn: (id: number) => api<void>(`/admin/parcelles/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["admin-parcelles"] });
      client.invalidateQueries({ queryKey: ["stats"] });
      setASupprimer(null);
      notifier(t("fait"));
    },
  });

  const liste = useMemo(() => {
    const q = recherche.trim().toLowerCase();
    return (parcelles.data ?? []).filter((p) => (culture === "toutes" || p.culture === culture) &&
      (!q || p.nom.toLowerCase().includes(q) || p.proprietaire.nom.toLowerCase().includes(q)));
  }, [parcelles.data, culture, recherche]);
  const compter = (c: string) => (parcelles.data ?? []).filter((p) => c === "toutes" || p.culture === c).length;
  const n = (v: number) => nombre(v, langue);

  return (
    <>
      <EnTete titre={t("pc_titre")} sousTitre={t("pc_sous_titre")} />
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <Onglets valeur={culture} changer={setCulture} choix={[
          { valeur: "toutes", label: t("tous"), nombre: compter("toutes") },
          ...CULTURES.filter((c) => compter(c) > 0).map((c) => ({ valeur: c, label: tv("c", c), nombre: compter(c) })),
        ]} />
        <div className="relative mb-2 w-full sm:w-80">
          <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-encre-3" aria-hidden />
          <input className={classeSaisie + " ps-9"} placeholder={t("pc_rechercher")} value={recherche}
            onChange={(e) => setRecherche(e.target.value)} aria-label={t("pc_rechercher")} />
        </div>
      </div>

      <div className="overflow-hidden rounded-[10px] border border-trait bg-surface shadow-panneau">
        {parcelles.isPending ? <Chargement /> : parcelles.isError ? (
          <div className="p-4"><Erreur message={texteErreur(parcelles.error)} reessayer={() => parcelles.refetch()} /></div>
        ) : !liste.length ? <Vide>{t("pc_vide")}</Vide> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-trait text-[12.5px] text-encre-2">
                <tr>
                  <th className="px-5 py-3 text-start font-medium">{t("nav_parcelles")}</th>
                  <th className="px-5 py-3 text-start font-medium">{t("agriculteur")}</th>
                  <th className="px-5 py-3 text-end font-medium">{t("surface")}</th>
                  <th className="px-5 py-3 text-start font-medium">{t("gps")}</th>
                  <th className="px-5 py-3 text-end font-medium">{t("nav_conversations")}</th>
                  <th className="px-5 py-3 text-end font-medium">{t("traitements")}</th>
                  <th className="px-5 py-3 text-start font-medium">{t("derniere_activite")}</th>
                  <th className="px-5 py-3"><span className="sr-only">{t("actions")}</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-trait">
                {liste.map((p) => (
                  <tr key={p.id} className="transition-colors hover:bg-surface-2/60">
                    <td className="px-5 py-3">
                      <div className="font-medium">{p.nom}</div>
                      <div className="text-[12px] text-encre-3">
                        {tv("c", p.culture)}{p.date_plantation ? `, ${t("plantation").toLowerCase()} ${mois(p.date_plantation, langue)}` : ""}
                      </div>
                    </td>
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-2.5"><Avatar nom={p.proprietaire.nom} petit />{p.proprietaire.nom}</div>
                    </td>
                    <td className="chiffres px-5 py-3 text-end">{p.surface_ha === null ? "—" : `${nombre(p.surface_ha, langue)} ha`}</td>
                    <td className="px-5 py-3">
                      {p.gps ? <Badge ton="bon" icone={false}><MapPin className="size-3" aria-hidden />{t("avec_gps")}</Badge>
                        : <Badge ton="neutre" icone={false}>{t("sans_gps")}</Badge>}
                    </td>
                    <td className="chiffres px-5 py-3 text-end">
                      {p.nb_conversations ? <Link to={`/conversations?q=${encodeURIComponent(p.proprietaire.nom)}`} className="text-bleu hover:underline">
                        {n(p.nb_conversations)}</Link> : "0"}
                      <span className="text-encre-3"> ({n(p.nb_questions)} {t(p.nb_questions === 1 ? "question_1" : "questions_n")})</span>
                    </td>
                    <td className="chiffres px-5 py-3 text-end">{n(p.nb_traitements)}</td>
                    <td className="px-5 py-3 whitespace-nowrap text-encre-2">{p.derniere_question ? ilYA(p.derniere_question, langue) : t("jamais")}</td>
                    <td className="px-5 py-3 text-end">
                      <MenuActions label={`${t("plus_actions")} : ${p.nom}`} actions={[
                        { label: t("supprimer"), icone: Trash2, danger: true, onClick: () => setASupprimer(p) },
                      ]} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Confirmation ouverte={aSupprimer !== null} titre={`${t("supprimer")} : ${aSupprimer?.nom ?? ""}`}
        texte={t("pc_supprimer_texte")} enCours={suppression.isPending}
        erreur={suppression.isError ? texteErreur(suppression.error) : null}
        annuler={() => { setASupprimer(null); suppression.reset(); }}
        confirmer={() => aSupprimer && suppression.mutate(aSupprimer.id)} />
      <Notification message={message} />
    </>
  );
}
