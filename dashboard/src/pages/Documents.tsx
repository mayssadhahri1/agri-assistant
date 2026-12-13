// F8 : base de connaissances — ajouter un PDF / Word / page web, modifier les infos, réindexer, supprimer,
// et tester la recherche (ce que l'assistant recevrait).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, FileType2, Globe, Pencil, RefreshCw, Search, Trash2, Upload } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Badge, Bouton, Champ, Chargement, classeSaisie, cx, EnTete, Erreur, Fenetre, Notification, Panneau, tonStatut, Vide } from "../components/ui";
import { api, texteErreur } from "../lib/api";
import { date, nombre } from "../lib/format";
import { useLangue } from "../lib/i18n";
import type { Document, Resultat } from "../lib/types";
import { useNotification } from "../lib/useNotification";

const CULTURES = ["olivier", "tomate", "ble", "agrumes", "palmier_dattier", "autre"] as const;
const SAISONS = ["printemps", "ete", "automne", "hiver"] as const;

interface Infos {
  titre: string;
  culture: string;
  theme: string;
  langue: string;
  region: string;
  saison: string;
}
const INFOS_VIDES: Infos = { titre: "", culture: "", theme: "", langue: "", region: "", saison: "" };

/** Champs vides → null (le backend comprend « pas de filtre »). */
function nettoyer(infos: Infos) {
  return Object.fromEntries(Object.entries(infos).map(([k, v]) => [k, v.trim() || null]));
}

export default function Documents() {
  const { t, tv, langue } = useLangue();
  const client = useQueryClient();
  const { message, notifier } = useNotification();
  const [fenetre, setFenetre] = useState<null | "fichier" | "web" | Document>(null);

  const documents = useQuery({ queryKey: ["documents"], queryFn: () => api<Document[]>("/documents") });
  const rafraichir = () => {
    client.invalidateQueries({ queryKey: ["documents"] });
    client.invalidateQueries({ queryKey: ["etat"] });
    client.invalidateQueries({ queryKey: ["stats"] });
  };
  const reindexer = useMutation({
    mutationFn: (id: number) => api<Document>(`/documents/${id}/reindexer`, { method: "POST" }),
    onSuccess: () => { rafraichir(); notifier(t("fait")); },
  });
  const supprimer = useMutation({
    mutationFn: (id: number) => api<void>(`/documents/${id}`, { method: "DELETE" }),
    onSuccess: () => { rafraichir(); notifier(t("fait")); },
  });

  const IconeType = { pdf: FileText, docx: FileType2, web: Globe };

  return (
    <>
      <EnTete titre={t("dc_titre")} sousTitre={t("dc_sous_titre")} actions={<>
        <Bouton onClick={() => setFenetre("web")}><Globe className="size-4" aria-hidden />{t("dc_ajouter_web")}</Bouton>
        <Bouton variante="principal" onClick={() => setFenetre("fichier")}><Upload className="size-4" aria-hidden />{t("dc_ajouter_fichier")}</Bouton>
      </>} />

      {(reindexer.isError || supprimer.isError) && (
        <div className="mb-4"><Erreur message={texteErreur(reindexer.error ?? supprimer.error)} /></div>
      )}

      <div className="grid gap-5 xl:grid-cols-[1fr_400px]">
        <div className="overflow-hidden rounded-[10px] border border-trait bg-surface shadow-panneau self-start">
          {documents.isPending ? <Chargement /> : documents.isError ? (
            <div className="p-4"><Erreur message={texteErreur(documents.error)} reessayer={() => documents.refetch()} /></div>
          ) : !documents.data.length ? <Vide>{t("dc_vide")}</Vide> : (
            <ul className="divide-y divide-trait">
              {documents.data.map((d) => {
                const Icone = IconeType[d.type] ?? FileText;
                return (
                  <li key={d.id} className="flex flex-wrap items-start gap-3.5 px-5 py-4 transition-colors hover:bg-surface-2/50">
                    <span className="grid size-9 shrink-0 place-items-center rounded-md border border-trait text-encre-2">
                      <Icone className="size-[18px]" aria-hidden />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium" dir="auto">{d.titre}</span>
                        <Badge ton={tonStatut(d.statut)}>{tv("s", d.statut)}</Badge>
                      </div>
                      <div className="mt-1.5 flex flex-wrap gap-x-3.5 gap-y-1 text-[12.5px] text-encre-2">
                        <span className="uppercase">{d.type}</span>
                        <span className="chiffres">{nombre(d.nb_chunks, langue)} {t("extraits")}</span>
                        <span>{d.culture ? tv("c", d.culture) : t("toutes_cultures")}</span>
                        {d.theme && <span>{d.theme}</span>}
                        {d.region && <span>{d.region}</span>}
                        {d.saison && <span>{d.saison === "toute_annee" ? t("toute_annee") : tv("sa", d.saison)}</span>}
                        {d.langue && <span>{tv("l", d.langue)}</span>}
                        <span className="chiffres">{date(d.created_at, langue)}</span>
                      </div>
                    </div>
                    <div className="flex gap-1">
                      <Bouton petit variante="discret" onClick={() => setFenetre(d)} aria-label={`${t("modifier")} ${d.titre}`} title={t("modifier")}>
                        <Pencil className="size-4" aria-hidden /></Bouton>
                      <Bouton petit variante="discret" chargement={reindexer.isPending && reindexer.variables === d.id}
                        onClick={() => reindexer.mutate(d.id)} aria-label={`${t("reindexer")} ${d.titre}`} title={t("reindexer")}>
                        {!(reindexer.isPending && reindexer.variables === d.id) && <RefreshCw className="size-4" aria-hidden />}</Bouton>
                      <Bouton petit variante="discret" className="hover:text-critique"
                        chargement={supprimer.isPending && supprimer.variables === d.id}
                        onClick={() => { if (window.confirm(t("dc_supprimer_confirmer"))) supprimer.mutate(d.id); }}
                        aria-label={`${t("supprimer")} ${d.titre}`} title={t("supprimer")}>
                        {!(supprimer.isPending && supprimer.variables === d.id) && <Trash2 className="size-4" aria-hidden />}</Bouton>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <TesteurRecherche />
      </div>

      <Fenetre ouverte={fenetre !== null} large
        titre={fenetre === "fichier" ? t("dc_ajouter_fichier") : fenetre === "web" ? t("dc_ajouter_web") : t("modifier")}
        fermer={() => setFenetre(null)}>
        {fenetre !== null && (
          <FormulaireDocument mode={fenetre} annuler={() => setFenetre(null)}
            fin={() => { setFenetre(null); rafraichir(); notifier(t("fait")); }} />
        )}
      </Fenetre>
      <Notification message={message} />
    </>
  );
}

function ChampsInfos({ infos, setInfos }: { infos: Infos; setInfos: (i: Infos) => void }) {
  const { t, tv } = useLangue();
  const maj = (cle: keyof Infos) => (e: { target: { value: string } }) => setInfos({ ...infos, [cle]: e.target.value });
  return (
    <>
      <Champ label={t("titre")}><input className={classeSaisie} value={infos.titre} onChange={maj("titre")} maxLength={255} /></Champ>
      <div className="grid gap-4 sm:grid-cols-3">
        <Champ label={t("culture")}>
          <select className={classeSaisie} value={infos.culture} onChange={maj("culture")}>
            <option value="">{t("toutes_cultures")}</option>
            {CULTURES.map((c) => <option key={c} value={c}>{tv("c", c)}</option>)}
          </select>
        </Champ>
        <Champ label={t("saison")}>
          <select className={classeSaisie} value={infos.saison} onChange={maj("saison")}>
            <option value="">—</option>
            <option value="toute_annee">{t("toute_annee")}</option>
            {SAISONS.map((s) => <option key={s} value={s}>{tv("sa", s)}</option>)}
          </select>
        </Champ>
        <Champ label={t("langue")}>
          <select className={classeSaisie} value={infos.langue} onChange={maj("langue")}>
            <option value="">—</option>
            <option value="fr">{tv("l", "fr")}</option>
            <option value="ar">{tv("l", "ar")}</option>
          </select>
        </Champ>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Champ label={t("theme")}><input className={classeSaisie} value={infos.theme} onChange={maj("theme")} placeholder="maladies, irrigation, taille…" maxLength={100} /></Champ>
        <Champ label={t("region")}><input className={classeSaisie} value={infos.region} onChange={maj("region")} placeholder="Sahel, Cap Bon, Sud…" maxLength={100} /></Champ>
      </div>
    </>
  );
}

function FormulaireDocument({ mode, fin, annuler }: { mode: "fichier" | "web" | Document; fin: () => void; annuler: () => void }) {
  const { t } = useLangue();
  const existant = typeof mode === "object" ? mode : null;
  const [infos, setInfos] = useState<Infos>(existant ? {
    titre: existant.titre, culture: existant.culture ?? "", theme: existant.theme ?? "",
    langue: existant.langue ?? "", region: existant.region ?? "", saison: existant.saison ?? "",
  } : INFOS_VIDES);
  const [fichier, setFichier] = useState<File | null>(null);
  const [url, setUrl] = useState("");

  const envoi = useMutation({
    mutationFn: async () => {
      if (existant) {
        // « culture vide » = document général : le backend attend « toutes » pour retirer la culture
        const corps = nettoyer(infos);
        if (!corps.culture && existant.culture) corps.culture = "toutes";
        return api<Document>(`/documents/${existant.id}`, { method: "PATCH", body: JSON.stringify(corps) });
      }
      if (mode === "web") {
        return api<Document>("/documents/web", { method: "POST", body: JSON.stringify({ ...nettoyer(infos), url }) });
      }
      const form = new FormData();
      form.append("fichier", fichier!);
      Object.entries(infos).forEach(([k, v]) => { if (v.trim()) form.append(k, v.trim()); });
      return api<Document>("/documents", { method: "POST", body: form });
    },
    onSuccess: fin,
  });

  return (
    <form onSubmit={(e: FormEvent) => { e.preventDefault(); envoi.mutate(); }} className="space-y-4">
      {mode === "fichier" && (
        <Champ label={t("fichier")} aide="PDF ou Word (.docx), 20 Mo maximum">
          <input type="file" accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            onChange={(e) => setFichier(e.target.files?.[0] ?? null)}
            className="block w-full text-sm file:me-3 file:rounded-md file:border-0 file:bg-olive-pale file:px-3 file:py-2 file:font-medium file:text-olive" />
        </Champ>
      )}
      {mode === "web" && (
        <Champ label={t("adresse_web")}>
          <input className={classeSaisie} type="url" dir="ltr" required pattern="https?://.+" placeholder="https://…" value={url} onChange={(e) => setUrl(e.target.value)} />
        </Champ>
      )}
      <ChampsInfos infos={infos} setInfos={setInfos} />
      {envoi.isError && <Erreur message={texteErreur(envoi.error)} />}
      <div className="flex justify-end gap-2 pt-2">
        <Bouton type="button" variante="discret" onClick={annuler}>{t("annuler")}</Bouton>
        <Bouton type="submit" variante="principal" chargement={envoi.isPending}
          disabled={mode === "fichier" && !fichier}>{existant ? t("enregistrer") : t("ajouter")}</Bouton>
      </div>
    </form>
  );
}

function TesteurRecherche() {
  const { t, tv } = useLangue();
  const [question, setQuestion] = useState("");
  const [culture, setCulture] = useState("");
  const [mode, setMode] = useState<"hybride" | "semantique" | "mots_cles">("hybride");
  const recherche = useMutation({
    mutationFn: () => api<Resultat[]>("/documents/recherche", {
      method: "POST", body: JSON.stringify({ question, culture: culture || null, mode, nb: 5 }),
    }),
  });

  return (
    <Panneau titre={<span className="flex items-center gap-2"><Search className="size-4" aria-hidden />{t("dc_tester")}</span>} className="self-start">
      <p className="mb-4 text-sm text-encre-2">{t("dc_tester_texte")}</p>
      <form onSubmit={(e) => { e.preventDefault(); recherche.mutate(); }} className="space-y-3">
        <Champ label={t("question")}>
          <textarea className={classeSaisie + " min-h-20"} value={question} onChange={(e) => setQuestion(e.target.value)}
            required minLength={2} placeholder="Taches noires sur les feuilles d'olivier…" />
        </Champ>
        <div className="grid grid-cols-2 gap-3">
          <Champ label={t("culture")}>
            <select className={classeSaisie} value={culture} onChange={(e) => setCulture(e.target.value)}>
              <option value="">{t("toutes_cultures")}</option>
              {CULTURES.map((c) => <option key={c} value={c}>{tv("c", c)}</option>)}
            </select>
          </Champ>
          <Champ label={t("mode")}>
            <select className={classeSaisie} value={mode} onChange={(e) => setMode(e.target.value as typeof mode)}>
              <option value="hybride">{t("mode_hybride")}</option>
              <option value="semantique">{t("mode_semantique")}</option>
              <option value="mots_cles">{t("mode_mots_cles")}</option>
            </select>
          </Champ>
        </div>
        <Bouton type="submit" variante="principal" className="w-full" chargement={recherche.isPending}>{t("chercher")}</Bouton>
      </form>

      {recherche.isError && <div className="mt-4"><Erreur message={texteErreur(recherche.error)} /></div>}
      {recherche.isSuccess && (
        recherche.data.length ? (
          <ol className="mt-5 space-y-3">
            {recherche.data.map((r, i) => (
              <li key={i} className="rounded-md border border-trait p-3">
                <div className="mb-1.5 flex items-center justify-between gap-2 text-xs">
                  <span className="truncate font-medium" title={r.source}>{r.source}{r.page ? ` · ${t("page")} ${r.page}` : ""}</span>
                  <span className="chiffres shrink-0 rounded bg-bleu-pale px-1.5 py-0.5 text-bleu" title="score">{r.score.toFixed(3)}</span>
                </div>
                <p className={cx("text-sm leading-relaxed text-encre-2 line-clamp-4")}>{r.extrait}</p>
              </li>
            ))}
          </ol>
        ) : <p className="mt-4 text-sm text-encre-2">{t("aucun_resultat")}</p>
      )}
    </Panneau>
  );
}
