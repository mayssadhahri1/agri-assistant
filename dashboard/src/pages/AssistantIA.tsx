// F8 « gérer les modèles » : choisir le modèle VLM et régler l'assistant (seuil de confiance, RAG, longueur).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Bouton, Chargement, classeSaisie, cx, EnTete, Erreur, Notification, Panneau } from "../components/ui";
import { api, texteErreur } from "../lib/api";
import { date } from "../lib/format";
import { useLangue } from "../lib/i18n";
import type { Parametres } from "../lib/types";
import { useNotification } from "../lib/useNotification";

type Reglages = Pick<Parametres, "vlm_modele" | "seuil_confiance" | "rag_actif" | "rag_nb_passages" | "vlm_max_mots">;

export default function AssistantIA() {
  const { t, langue } = useLangue();
  const client = useQueryClient();
  const { message, notifier } = useNotification();
  const parametres = useQuery({ queryKey: ["parametres"], queryFn: () => api<Parametres>("/admin/parametres") });
  const [f, setF] = useState<Reglages | null>(null);
  useEffect(() => { if (parametres.data && !f) setF(parametres.data); }, [parametres.data, f]);

  const envoi = useMutation({
    mutationFn: (r: Reglages) => api<Parametres>("/admin/parametres", { method: "PATCH", body: JSON.stringify(r) }),
    onSuccess: (p) => {
      client.setQueryData(["parametres"], p);
      client.invalidateQueries({ queryKey: ["etat"] });
      setF(p);
      notifier(t("fait"));
    },
  });

  if (parametres.isPending || !f) return parametres.isError
    ? <Erreur message={texteErreur(parametres.error)} reessayer={() => parametres.refetch()} /> : <Chargement />;
  const p = parametres.data!;
  const modeles = p.modeles_installes.includes(f.vlm_modele) ? p.modeles_installes : [f.vlm_modele, ...p.modeles_installes];
  const change = (Object.keys(f) as (keyof Reglages)[]).some((k) => f[k] !== p[k]);

  return (
    <>
      <EnTete titre={t("ia_titre")} sousTitre={t("ia_sous_titre")} />
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); envoi.mutate(f); }} className="max-w-3xl space-y-5">
        <Panneau titre={t("ia_modele")} sousTitre={t("ia_modele_aide")}>
          {!p.ollama && (
            <div className="mb-4 flex items-center gap-2 rounded-md bg-attention-pale px-3 py-2 text-[13.5px] text-attention">
              <AlertTriangle className="size-4" aria-hidden />{t("ia_ollama_ko")}
            </div>
          )}
          <div className="grid gap-2 sm:grid-cols-2" role="radiogroup" aria-label={t("ia_modele")}>
            {modeles.map((m) => (
              <label key={m} className={cx("flex cursor-pointer items-center gap-3 rounded-md border px-3.5 py-3 transition-colors",
                f.vlm_modele === m ? "border-bleu bg-bleu-pale" : "border-trait-fort hover:bg-surface-2")}>
                <input type="radio" name="modele" value={m} checked={f.vlm_modele === m}
                  onChange={() => setF({ ...f, vlm_modele: m })} className="size-4 accent-[var(--bleu)]" />
                <span className="font-medium" dir="ltr">{m}</span>
              </label>
            ))}
          </div>
        </Panneau>

        <Panneau titre={t("ia_seuil")} sousTitre={t("ia_seuil_aide")}>
          <Curseur valeur={f.seuil_confiance} min={0} max={1} pas={0.05} label={t("ia_seuil")}
            affichage={`${Math.round(f.seuil_confiance * 100)} %`} changer={(v) => setF({ ...f, seuil_confiance: v })} />
        </Panneau>

        <Panneau titre={t("ia_rag")} sousTitre={t("ia_rag_aide")} action={
          <Interrupteur actif={f.rag_actif} label={t("ia_rag")} changer={(v) => setF({ ...f, rag_actif: v })}
            textes={[t("active"), t("desactivee")]} />}>
          <div className={cx(!f.rag_actif && "pointer-events-none opacity-45")}>
            <Ligne label={t("ia_passages")} aide={t("ia_passages_aide")}>
              <Curseur valeur={f.rag_nb_passages} min={1} max={8} pas={1} label={t("ia_passages")}
                affichage={String(f.rag_nb_passages)} changer={(v) => setF({ ...f, rag_nb_passages: v })} />
            </Ligne>
          </div>
        </Panneau>

        <Panneau titre={t("ia_mots")} sousTitre={t("ia_mots_aide")}>
          <input type="number" min={100} max={4000} step={50} className={classeSaisie + " w-40"} value={f.vlm_max_mots}
            onChange={(e) => setF({ ...f, vlm_max_mots: Number(e.target.value) })} aria-label={t("ia_mots")} />
        </Panneau>

        {envoi.isError && <Erreur message={texteErreur(envoi.error)} />}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-[13px] text-encre-2">
            {p.modifie_le ? `${t("ia_modifie")} : ${date(p.modifie_le, langue)}${p.modifie_par ? ` ${t("ia_par")} ${p.modifie_par}` : ""}` : ""}
          </p>
          <div className="flex gap-2">
            <Bouton type="button" variante="discret" disabled={!change} onClick={() => setF(p)}>{t("annuler")}</Bouton>
            <Bouton type="submit" variante="principal" disabled={!change} chargement={envoi.isPending}>{t("enregistrer")}</Bouton>
          </div>
        </div>
      </form>
      <Notification message={message} />
    </>
  );
}

function Ligne({ label, aide, children }: { label: string; aide: string; children: ReactNode }) {
  return (
    <div>
      <div className="text-[13.5px] font-medium">{label}</div>
      <div className="mb-3 text-[12.5px] text-encre-2">{aide}</div>
      {children}
    </div>
  );
}

function Curseur({ valeur, min, max, pas, label, affichage, changer }:
  { valeur: number; min: number; max: number; pas: number; label: string; affichage: string; changer: (v: number) => void }) {
  return (
    <div className="flex items-center gap-4">
      <input type="range" min={min} max={max} step={pas} value={valeur} aria-label={label}
        onChange={(e) => changer(Number(e.target.value))} className="h-1.5 flex-1 accent-[var(--olive)]" />
      <span className="chiffres w-14 text-end text-[15px] font-semibold">{affichage}</span>
    </div>
  );
}

function Interrupteur({ actif, label, textes, changer }:
  { actif: boolean; label: string; textes: [string, string]; changer: (v: boolean) => void }) {
  return (
    <button type="button" role="switch" aria-checked={actif} aria-label={label} onClick={() => changer(!actif)}
      className="flex shrink-0 items-center gap-2 text-[13px] font-medium">
      <span className={actif ? "text-bon" : "text-encre-2"}>{actif ? textes[0] : textes[1]}</span>
      <span className={cx("relative h-5 w-9 rounded-full transition-colors", actif ? "bg-olive" : "bg-trait-fort")}>
        <span className={cx("absolute top-0.5 size-4 rounded-full bg-white shadow transition-all", actif ? "start-[18px]" : "start-0.5")} />
      </span>
    </button>
  );
}
