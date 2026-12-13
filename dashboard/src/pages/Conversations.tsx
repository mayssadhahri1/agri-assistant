// F5 / F8 : les conversations des agriculteurs (liste à gauche, échange complet à droite).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Camera, Search, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { MessageFil } from "../components/Echange";
import { Avatar, Badge, Bouton, Chargement, Confirmation, cx, classeSaisie, EnTete, Erreur, Notification, Vide } from "../components/ui";
import { api, texteErreur } from "../lib/api";
import { ilYA } from "../lib/format";
import { useLangue } from "../lib/i18n";
import type { ConversationAdmin, ConversationDetail } from "../lib/types";
import { useNotification } from "../lib/useNotification";

const CULTURES = ["olivier", "tomate", "ble", "agrumes", "palmier_dattier", "autre"] as const;

/** Valeur qui ne change qu'après une petite pause de frappe (évite une requête par lettre). */
function useApresPause<T>(valeur: T, ms = 300): T {
  const [v, setV] = useState(valeur);
  useEffect(() => { const id = setTimeout(() => setV(valeur), ms); return () => clearTimeout(id); }, [valeur, ms]);
  return v;
}

export default function Conversations() {
  const { t, tv, langue } = useLangue();
  const client = useQueryClient();
  const { message, notifier } = useNotification();
  const [params] = useSearchParams();
  const [recherche, setRecherche] = useState(params.get("q") ?? "");
  const [culture, setCulture] = useState("");
  const [langueFiltre, setLangueFiltre] = useState("");
  const [choisi, setChoisi] = useState<number | null>(null);
  const [aSupprimer, setASupprimer] = useState(false);
  const q = useApresPause(recherche.trim());

  const filtres = new URLSearchParams({ ...(q && { q }), ...(culture && { culture }), ...(langueFiltre && { langue: langueFiltre }) });
  const liste = useQuery({
    queryKey: ["admin-conversations", q, culture, langueFiltre],
    queryFn: () => api<ConversationAdmin[]>(`/admin/conversations?${filtres}`),
  });
  const detail = useQuery({
    queryKey: ["conversation", choisi],
    queryFn: () => api<ConversationDetail>(`/conversations/${choisi}`),
    enabled: choisi !== null,
  });
  useEffect(() => {
    if (liste.data && !liste.data.some((c) => c.id === choisi)) {
      setChoisi(window.matchMedia?.("(min-width: 1024px)").matches ? liste.data[0]?.id ?? null : null);
    }
  }, [liste.data, choisi]);
  const suppression = useMutation({
    mutationFn: (id: number) => api<void>(`/conversations/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["admin-conversations"] });
      client.invalidateQueries({ queryKey: ["stats"] });
      setASupprimer(false);
      setChoisi(null);
      notifier(t("fait"));
    },
  });
  const resume = liste.data?.find((c) => c.id === choisi);

  return (
    <>
      <EnTete titre={t("cv_titre")} sousTitre={t("cv_sous_titre")} />
      <div className="mb-5 grid gap-3 sm:grid-cols-[minmax(0,1fr)_200px_200px]">
        <div className="relative">
          <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-encre-3" aria-hidden />
          <input className={classeSaisie + " ps-9"} placeholder={t("cv_rechercher")} value={recherche}
            onChange={(e) => setRecherche(e.target.value)} aria-label={t("cv_rechercher")} />
        </div>
        <select className={classeSaisie} value={culture} onChange={(e) => setCulture(e.target.value)} aria-label={t("culture")}>
          <option value="">{t("toutes_cultures")}</option>
          {CULTURES.map((c) => <option key={c} value={c}>{tv("c", c)}</option>)}
        </select>
        <select className={classeSaisie} value={langueFiltre} onChange={(e) => setLangueFiltre(e.target.value)} aria-label={t("langue")}>
          <option value="">{t("toutes_langues")}</option>
          <option value="fr">{tv("l", "fr")}</option>
          <option value="ar">{tv("l", "ar")}</option>
        </select>
      </div>

      {liste.isPending ? <Chargement /> : liste.isError ? (
        <Erreur message={texteErreur(liste.error)} reessayer={() => liste.refetch()} />
      ) : !liste.data.length ? (
        <div className="rounded-[10px] border border-trait bg-surface shadow-panneau"><Vide>{t("cv_vide")}</Vide></div>
      ) : (
        <div className="grid gap-5 lg:grid-cols-[360px_1fr]">
          <ul className={cx("defilement self-start overflow-hidden rounded-[10px] border border-trait bg-surface shadow-panneau divide-y divide-trait lg:max-h-[calc(100vh-15rem)] lg:overflow-y-auto",
            choisi !== null && "hidden lg:block")} aria-label={t("cv_titre")}>
            {liste.data.map((c) => (
              <li key={c.id}>
                <button onClick={() => setChoisi(c.id)} aria-current={c.id === choisi}
                  className={cx("block w-full px-4 py-3.5 text-start transition-colors",
                    c.id === choisi ? "relative bg-surface-2 before:absolute before:inset-y-0 before:start-0 before:w-[3px] before:bg-bleu" : "hover:bg-surface-2/60")}>
                  <div className="flex items-center gap-2 text-[13px]">
                    <Avatar nom={c.agriculteur.nom} petit />
                    <span className="truncate font-medium">{c.agriculteur.nom}</span>
                    <span className="ms-auto shrink-0 text-[12px] text-encre-3">{ilYA(c.derniere_date ?? c.created_at, langue)}</span>
                  </div>
                  <p className="mt-2 line-clamp-2 text-[13.5px]" dir="auto">{c.derniere_question ?? "—"}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-encre-2">
                    <span>{c.culture ? tv("c", c.culture) : t("sans_parcelle")}</span>
                    <span className="chiffres">{c.nb_questions} {t(c.nb_questions === 1 ? "question_1" : "questions_n")}</span>
                    {c.avec_photos && <Camera className="size-3.5 text-encre-3" aria-label={t("avec_photos")} />}
                    {c.a_verifier && <Badge ton="attention">{t("a_verifier")}</Badge>}
                  </div>
                </button>
              </li>
            ))}
          </ul>

          {choisi === null ? (
            <div className="hidden rounded-[10px] border border-dashed border-trait-fort lg:block"><Vide>{t("cv_choisir")}</Vide></div>
          ) : (
            <section className="min-w-0 space-y-3">
              <div className="flex flex-wrap items-center gap-3">
                <button onClick={() => setChoisi(null)} className="inline-flex items-center gap-1.5 text-sm text-bleu lg:hidden">
                  <ArrowLeft className="size-4 rtl:-scale-x-100" aria-hidden />{t("cv_titre")}
                </button>
                {resume && (
                  <div className="min-w-0">
                    <h2 className="text-[17px] font-semibold">{resume.agriculteur.nom}</h2>
                    <p className="text-[13px] text-encre-2">
                      {resume.parcelle ? `${resume.parcelle} (${tv("c", resume.culture)})` : t("sans_parcelle")}
                    </p>
                  </div>
                )}
                <Bouton petit variante="danger" className="ms-auto" onClick={() => setASupprimer(true)}>
                  <Trash2 className="size-4" aria-hidden />{t("supprimer")}
                </Bouton>
              </div>
              {detail.isPending ? <Chargement /> : detail.isError ? (
                <Erreur message={texteErreur(detail.error)} reessayer={() => detail.refetch()} />
              ) : detail.data.messages.map((m) => <MessageFil key={m.id} m={m} />)}
            </section>
          )}
        </div>
      )}

      <Confirmation ouverte={aSupprimer} titre={t("supprimer")} texte={t("cv_supprimer_texte")}
        enCours={suppression.isPending} erreur={suppression.isError ? texteErreur(suppression.error) : null}
        annuler={() => { setASupprimer(false); suppression.reset(); }}
        confirmer={() => choisi !== null && suppression.mutate(choisi)} />
      <Notification message={message} />
    </>
  );
}
