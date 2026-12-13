// F7 : file de l'expert — dossiers à vérifier (liste à gauche, détail à droite) et décision.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, BookCheck, BookPlus, Bot, Check, CircleSlash, Download, Pencil, ThumbsDown, ThumbsUp, User as IconeUser } from "lucide-react";
import { useEffect, useState } from "react";
import { OutilsAgent, Photos, Sources } from "../components/Echange";
import { Badge, Bouton, Chargement, classeSaisie, cx, EnTete, Erreur, Notification, Onglets, Panneau, tonStatut, Vide } from "../components/ui";
import { api, telecharger, texteErreur } from "../lib/api";
import { date, ilYA } from "../lib/format";
import { useLangue, type Cle } from "../lib/i18n";
import type { Dossier, Message, StatutExpert } from "../lib/types";
import { useNotification } from "../lib/useNotification";

type Filtre = StatutExpert | "tous";
type Decision = "valide" | "corrige" | "rejete";

export default function Expert() {
  const { t, tv, langue } = useLangue();
  const [filtre, setFiltre] = useState<Filtre>("en_attente");
  const [choisi, setChoisi] = useState<number | null>(null);
  const { message, notifier } = useNotification();

  const dossiers = useQuery({
    queryKey: ["dossiers", filtre],
    queryFn: () => api<Dossier[]>(`/expert/dossiers?statut=${filtre}`),
  });
  // Toujours un dossier ouvert sur grand écran : le premier de la liste
  useEffect(() => {
    if (dossiers.data && !dossiers.data.some((d) => d.id === choisi)) {
      setChoisi(window.matchMedia?.("(min-width: 1024px)").matches ? dossiers.data[0]?.id ?? null : null);
    }
  }, [dossiers.data, choisi]);
  const dossier = dossiers.data?.find((d) => d.id === choisi) ?? null;
  const exporter = useMutation({
    mutationFn: () => telecharger("/expert/export-finetuning", "corrections_experts.jsonl"),
    onSuccess: () => notifier(t("ex_export_ok")),
    onError: (e) => notifier(texteErreur(e)),
  });

  return (
    <>
      <EnTete titre={t("ex_titre")} sousTitre={t("ex_sous_titre")} actions={
        // F7 : les réponses vérifiées servent de données pour le fine-tuning (LoRA) du modèle
        <Bouton title={t("ex_export_aide")} chargement={exporter.isPending} onClick={() => exporter.mutate()}>
          <Download size={16} aria-hidden /> {t("ex_export")}
        </Bouton>
      } />
      <div className="mb-5">
        <Onglets<Filtre> valeur={filtre} changer={(f) => { setFiltre(f); setChoisi(null); }} choix={[
          { valeur: "en_attente", label: tv("s", "en_attente") },
          { valeur: "valide", label: tv("s", "valide") },
          { valeur: "corrige", label: tv("s", "corrige") },
          { valeur: "rejete", label: tv("s", "rejete") },
          { valeur: "tous", label: t("tous") },
        ]} />
      </div>

      {dossiers.isPending ? <Chargement /> : dossiers.isError ? (
        <Erreur message={texteErreur(dossiers.error)} reessayer={() => dossiers.refetch()} />
      ) : !dossiers.data.length ? (
        <div className="rounded-[10px] border border-trait bg-surface shadow-panneau"><Vide>{t("ex_vide")}</Vide></div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[340px_1fr]">
          {/* Liste des dossiers (cachée sur téléphone quand un dossier est ouvert) */}
          <ul className={cx("self-start overflow-hidden rounded-[10px] border border-trait bg-surface shadow-panneau divide-y divide-trait",
            dossier && "hidden lg:block")} aria-label={t("ex_titre")}>
            {dossiers.data.map((d) => (
              <li key={d.id}>
                <button onClick={() => setChoisi(d.id)} aria-current={d.id === choisi}
                  className={cx("block w-full px-4 py-3.5 text-start transition-colors",
                    d.id === choisi ? "relative bg-surface-2 before:absolute before:inset-y-0 before:start-0 before:w-[3px] before:bg-bleu" : "hover:bg-surface-2/60")}>
                  <div className="flex items-center justify-between gap-2">
                    <Badge ton={d.motif === "avis_negatif" ? "critique" : "attention"} icone={false}>
                      {d.motif ? t(`motif_${d.motif}` as Cle) : "—"}
                    </Badge>
                    <span className="text-xs text-encre-2">{ilYA(d.created_at, langue)}</span>
                  </div>
                  <p className="mt-2 line-clamp-2 text-[13.5px] font-medium" dir="auto">{d.question?.contenu || "—"}</p>
                  <div className="mt-1.5 flex items-center gap-2 text-xs text-encre-2">
                    {d.culture && <span>{tv("c", d.culture)}</span>}
                    {d.reponse.diagnostic && <span className="truncate">· {d.reponse.diagnostic}</span>}
                    {filtre === "tous" && <span className="ms-auto"><Badge ton={tonStatut(d.statut)}>{tv("s", d.statut)}</Badge></span>}
                  </div>
                </button>
              </li>
            ))}
          </ul>

          {dossier ? (
            <DetailDossier key={dossier.id} dossier={dossier} retour={() => setChoisi(null)}
              fin={() => notifier(t("fait"))} />
          ) : (
            <div className="hidden rounded-[10px] border border-dashed border-trait-fort lg:block"><Vide>{t("ex_choisir")}</Vide></div>
          )}
        </div>
      )}
      <Notification message={message} />
    </>
  );
}

function DetailDossier({ dossier, retour, fin }: { dossier: Dossier; retour: () => void; fin: () => void }) {
  const { t, tv, langue } = useLangue();
  const client = useQueryClient();
  const [decision, setDecision] = useState<Decision | null>(null);
  const [texte, setTexte] = useState(dossier.reponse.contenu);

  const envoyer = useMutation({
    mutationFn: () => api<Dossier>(`/expert/dossiers/${dossier.id}`, {
      method: "PATCH",
      body: JSON.stringify({ decision, correction: decision === "valide" ? null : texte }),
    }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["dossiers"] });
      client.invalidateQueries({ queryKey: ["stats"] });
      fin();
    },
  });

  const versBase = useMutation({
    mutationFn: () => api<Dossier>(`/expert/dossiers/${dossier.id}/base`, { method: "POST" }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["dossiers"] });
      client.invalidateQueries({ queryKey: ["documents"] });
      fin();
    },
  });
  const r = dossier.reponse;
  // « Corriger » part de la réponse de l'assistant ; « Rejeter » part d'un commentaire vide
  const choisirDecision = (v: Decision) => {
    setDecision(v);
    if (v === "rejete" && texte === r.contenu) setTexte("");
    if (v === "corrige" && !texte.trim()) setTexte(r.contenu);
  };
  const ouvert = dossier.statut === "en_attente";

  return (
    <article className="space-y-4">
      <button onClick={retour} className="inline-flex items-center gap-1.5 text-sm text-bleu lg:hidden">
        <ArrowLeft className="size-4 rtl:-scale-x-100" aria-hidden />{t("ex_titre")}
      </button>

      <Panneau titre={<span className="flex items-center gap-2"><IconeUser className="size-4" aria-hidden />{t("question_agri")}</span>}
        action={<span className="chiffres text-xs text-encre-2">{date(dossier.question?.created_at ?? dossier.created_at, langue)}</span>}>
        <BlocMessage m={dossier.question} />
      </Panneau>

      <Panneau titre={<span className="flex items-center gap-2"><Bot className="size-4" aria-hidden />{t("reponse_assistant")}</span>}
        action={<div className="flex gap-2">
          {r.diagnostic && <Badge ton="info" icone={false}>{t("diagnostic")} : {r.diagnostic}</Badge>}
          {r.confiance !== null && (
            <Badge ton={r.confiance < 0.5 ? "attention" : "neutre"} icone={false}>
              {t("confiance")} {Math.round(r.confiance * 100)} %
            </Badge>
          )}
        </div>}>
        <BlocMessage m={r} />

        <OutilsAgent m={r} />
        <Sources m={r} />
      </Panneau>

      {!!dossier.avis.length && (
        <Panneau titre={t("avis_agri")}>
          <ul className="space-y-2 text-sm">
            {dossier.avis.map((a, i) => (
              <li key={i} className="flex items-start gap-2">
                {a.utile ? <ThumbsUp className="mt-0.5 size-4 text-bon" aria-hidden /> : <ThumbsDown className="mt-0.5 size-4 text-critique" aria-hidden />}
                <div>
                  <span className="font-medium">{a.utile ? t("utile") : t("pas_utile")}</span>
                  {a.commentaire && <p className="text-encre-2">« {a.commentaire} »</p>}
                </div>
              </li>
            ))}
          </ul>
        </Panneau>
      )}

      {ouvert ? (
        <Panneau titre={t("decision")}>
          <div role="radiogroup" aria-label={t("decision")} className="grid gap-2 sm:grid-cols-3">
            {([
              ["valide", t("d_valider"), Check, "bon"],
              ["corrige", t("d_corriger"), Pencil, "bleu"],
              ["rejete", t("d_rejeter"), CircleSlash, "critique"],
            ] as const).map(([v, label, Icone, ton]) => (
              <button key={v} role="radio" aria-checked={decision === v} onClick={() => choisirDecision(v)}
                className={cx("flex items-center gap-2 rounded-md border px-3 py-2.5 text-sm font-medium transition-colors",
                  decision === v
                    ? { bon: "border-bon bg-bon-pale text-bon", bleu: "border-bleu bg-bleu-pale text-bleu", critique: "border-critique bg-critique-pale text-critique" }[ton]
                    : "border-trait hover:border-encre-2")}>
                <Icone className="size-4" aria-hidden />{label}
              </button>
            ))}
          </div>
          {(decision === "corrige" || decision === "rejete") && (
            <label className="mt-4 block">
              <span className="mb-1 block text-sm font-medium">{decision === "corrige" ? t("correction") : t("commentaire_rejet")}</span>
              <textarea className={classeSaisie + " min-h-40 leading-relaxed"} value={texte} onChange={(e) => setTexte(e.target.value)}
                required={decision === "corrige"} maxLength={3000} />
            </label>
          )}
          {envoyer.isError && <div className="mt-4"><Erreur message={texteErreur(envoyer.error)} /></div>}
          <div className="mt-4 flex justify-end">
            <Bouton variante="principal" disabled={!decision || (decision === "corrige" && !texte.trim())}
              chargement={envoyer.isPending} onClick={() => envoyer.mutate()}>{t("envoyer_decision")}</Bouton>
          </div>
        </Panneau>
      ) : (
        <Panneau titre={t("decision")}>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <Badge ton={tonStatut(dossier.statut)}>{tv("s", dossier.statut)}</Badge>
            {dossier.expert_nom && <span className="text-encre-2">{t("traite_par")} {dossier.expert_nom}, {date(dossier.traite_le, langue)}</span>}
          </div>
          {dossier.correction && <p className="mt-3 whitespace-pre-line rounded-md bg-surface-2 p-3 text-sm" dir="auto">{dossier.correction}</p>}
          {/* F7 : la bonne réponse enrichit la base de connaissances */}
          {(dossier.statut === "valide" || dossier.statut === "corrige") && (
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-trait pt-4">
              {dossier.dans_base ? (
                <span className="inline-flex items-center gap-2 text-[13.5px] font-medium text-bon">
                  <BookCheck className="size-4" aria-hidden />{t("ex_dans_base")}
                </span>
              ) : (<>
                <p className="max-w-md text-[13px] text-encre-2">{t("ex_base_texte")}</p>
                <Bouton variante="secondaire" chargement={versBase.isPending} onClick={() => versBase.mutate()}>
                  <BookPlus className="size-4" aria-hidden />{t("ex_base")}
                </Bouton>
              </>)}
              {versBase.isError && <div className="w-full"><Erreur message={texteErreur(versBase.error)} /></div>}
            </div>
          )}
        </Panneau>
      )}
    </article>
  );
}

function BlocMessage({ m }: { m: Message | null }) {
  if (!m) return <p className="text-encre-2">—</p>;
  return (
    <div>
      <p className="whitespace-pre-line text-[14px] leading-[1.65]" dir="auto">{m.contenu}</p>
      <Photos m={m} />
    </div>
  );
}
