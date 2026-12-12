// F6 : gestion des comptes — valider / refuser les inscriptions, désactiver / réactiver, créer un compte.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Check, RotateCcw, Search, UserPlus, X } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { Avatar, Badge, Bouton, Champ, Chargement, cx, classeSaisie, EnTete, Erreur, Fenetre, Notification, Onglets, tonStatut, Vide } from "../components/ui";
import { api, texteErreur } from "../lib/api";
import { useAuth } from "../lib/auth";
import { date } from "../lib/format";
import { useLangue } from "../lib/i18n";
import type { Role, StatutCompte, Utilisateur } from "../lib/types";
import { useNotification } from "../lib/useNotification";

type Filtre = "tous" | StatutCompte;

export default function Comptes() {
  const { t, tv, langue } = useLangue();
  const { utilisateur: moi } = useAuth();
  const client = useQueryClient();
  const { message, notifier } = useNotification();
  const [filtre, setFiltre] = useState<Filtre>("en_attente");
  const [recherche, setRecherche] = useState("");
  const [creation, setCreation] = useState(false);

  // On charge tous les comptes une fois : les onglets et la recherche filtrent dans le navigateur
  const comptes = useQuery({ queryKey: ["comptes"], queryFn: () => api<Utilisateur[]>("/admin/users") });

  const action = useMutation({
    mutationFn: ({ id, quoi }: { id: number; quoi: "valider" | "refuser" | "desactiver" | "reactiver" }) =>
      api<Utilisateur>(`/admin/users/${id}/${quoi}`, { method: "PATCH" }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["comptes"] });
      client.invalidateQueries({ queryKey: ["stats"] });
      notifier(t("fait"));
    },
  });

  const liste = useMemo(() => {
    const q = recherche.trim().toLowerCase();
    return (comptes.data ?? []).filter((u) =>
      (filtre === "tous" || u.statut === filtre) &&
      (!q || [u.nom, u.email, u.telephone].some((v) => v?.toLowerCase().includes(q))));
  }, [comptes.data, filtre, recherche]);

  const compter = (s: Filtre) => (comptes.data ?? []).filter((u) => s === "tous" || u.statut === s).length;

  return (
    <>
      <EnTete titre={t("cp_titre")} sousTitre={t("cp_sous_titre")}
        actions={<Bouton variante="principal" onClick={() => setCreation(true)}><UserPlus className="size-4" aria-hidden />{t("cp_creer")}</Bouton>} />

      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <Onglets<Filtre> valeur={filtre} changer={setFiltre} choix={[
          { valeur: "en_attente", label: tv("s", "en_attente"), nombre: compter("en_attente") },
          { valeur: "valide", label: tv("s", "valide"), nombre: compter("valide") },
          { valeur: "refuse", label: tv("s", "refuse"), nombre: compter("refuse") },
          { valeur: "tous", label: t("tous"), nombre: compter("tous") },
        ]} />
        <div className="relative mb-2 w-full sm:w-72">
          <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-encre-2" aria-hidden />
          <input className={classeSaisie + " ps-9"} placeholder={t("cp_rechercher")} value={recherche}
            onChange={(e) => setRecherche(e.target.value)} aria-label={t("cp_rechercher")} />
        </div>
      </div>

      {action.isError && <div className="mb-4"><Erreur message={texteErreur(action.error)} /></div>}

      <div className="overflow-hidden rounded-[10px] border border-trait bg-surface shadow-panneau">
        {comptes.isPending ? <Chargement /> : comptes.isError ? (
          <div className="p-4"><Erreur message={texteErreur(comptes.error)} reessayer={() => comptes.refetch()} /></div>
        ) : !liste.length ? <Vide>{t("cp_vide")}</Vide> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-trait text-[12.5px] text-encre-2">
                <tr>
                  <th className="px-5 py-3 text-start font-medium">{t("nom")}</th>
                  <th className="px-5 py-3 text-start font-medium">{t("contact")}</th>
                  <th className="px-5 py-3 text-start font-medium">{t("role")}</th>
                  <th className="px-5 py-3 text-start font-medium">{t("statut")}</th>
                  <th className="px-5 py-3 text-start font-medium">{t("inscrit")}</th>
                  <th className="px-5 py-3 text-end font-medium">{t("actions")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-trait">
                {liste.map((u) => {
                  const enCours = action.isPending && action.variables?.id === u.id;
                  const soiMeme = u.id === moi?.id;
                  return (
                    <tr key={u.id} className={cx("transition-colors hover:bg-surface-2/60", !u.actif && "text-encre-2")}>
                      <td className="px-5 py-3">
                        <div className="flex items-center gap-3">
                          <Avatar nom={u.nom} />
                          <div>
                            <div className="font-medium text-encre">{u.nom}</div>
                            <div className="text-[12px] text-encre-3">{tv("l", u.langue)}</div>
                          </div>
                        </div>
                      </td>
                      <td className="px-5 py-3" dir="ltr">
                        <div className="text-start">{u.email ?? "—"}</div>
                        {u.telephone && <div className="text-start text-xs text-encre-2">{u.telephone}</div>}
                      </td>
                      <td className="px-5 py-3">{tv("r", u.role)}</td>
                      <td className="px-5 py-3">
                        <div className="flex flex-wrap gap-1">
                          <Badge ton={tonStatut(u.statut)}>{tv("s", u.statut)}</Badge>
                          {!u.actif && <Badge ton="neutre">{t("desactive")}</Badge>}
                        </div>
                      </td>
                      <td className="chiffres px-4 py-3 whitespace-nowrap text-encre-2">{date(u.created_at, langue)}</td>
                      <td className="px-5 py-3">
                        <div className="flex justify-end gap-1.5">
                          {u.statut === "en_attente" && (<>
                            <Bouton petit variante="principal" chargement={enCours && action.variables?.quoi === "valider"}
                              onClick={() => action.mutate({ id: u.id, quoi: "valider" })}>
                              <Check className="size-4" aria-hidden />{t("valider")}</Bouton>
                            <Bouton petit variante="danger" chargement={enCours && action.variables?.quoi === "refuser"}
                              onClick={() => action.mutate({ id: u.id, quoi: "refuser" })}>
                              <X className="size-4" aria-hidden />{t("refuser")}</Bouton>
                          </>)}
                          {u.statut === "valide" && !soiMeme && (u.actif ? (
                            <Bouton petit variante="discret" chargement={enCours}
                              onClick={() => action.mutate({ id: u.id, quoi: "desactiver" })}>
                              <Ban className="size-4" aria-hidden />{t("desactiver")}</Bouton>
                          ) : (
                            <Bouton petit variante="secondaire" chargement={enCours}
                              onClick={() => action.mutate({ id: u.id, quoi: "reactiver" })}>
                              <RotateCcw className="size-4" aria-hidden />{t("reactiver")}</Bouton>
                          ))}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Fenetre ouverte={creation} titre={t("cp_creer")} fermer={() => setCreation(false)}>
        <FormulaireCompte fin={() => { setCreation(false); notifier(t("fait")); }} annuler={() => setCreation(false)} />
      </Fenetre>
      <Notification message={message} />
    </>
  );
}

function FormulaireCompte({ fin, annuler }: { fin: () => void; annuler: () => void }) {
  const { t, tv } = useLangue();
  const client = useQueryClient();
  const [f, setF] = useState({ nom: "", email: "", telephone: "", password: "", role: "expert" as Role, langue: "fr" });
  const creer = useMutation({
    mutationFn: () => api<Utilisateur>("/admin/users", {
      method: "POST",
      body: JSON.stringify({ ...f, email: f.email || null, telephone: f.telephone || null }),
    }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["comptes"] });
      client.invalidateQueries({ queryKey: ["stats"] });
      fin();
    },
  });
  const envoyer = (e: FormEvent) => { e.preventDefault(); creer.mutate(); };
  const maj = (cle: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [cle]: e.target.value });

  return (
    <form onSubmit={envoyer} className="space-y-4">
      <p className="text-sm text-encre-2">{t("cp_creer_texte")}</p>
      <Champ label={t("nom")}><input className={classeSaisie} value={f.nom} onChange={maj("nom")} required minLength={2} /></Champ>
      <div className="grid gap-4 sm:grid-cols-2">
        <Champ label={t("email")}><input className={classeSaisie} type="email" dir="ltr" value={f.email} onChange={maj("email")} /></Champ>
        <Champ label={t("telephone")}><input className={classeSaisie} dir="ltr" value={f.telephone} onChange={maj("telephone")} /></Champ>
      </div>
      <Champ label={t("mot_de_passe")} aide="8 caractères minimum, avec une lettre et un chiffre">
        <input className={classeSaisie} type="password" dir="ltr" value={f.password} onChange={maj("password")} required minLength={8} autoComplete="new-password" />
      </Champ>
      <div className="grid gap-4 sm:grid-cols-2">
        <Champ label={t("role")}>
          <select className={classeSaisie} value={f.role} onChange={maj("role")}>
            {(["expert", "agriculteur", "admin"] as const).map((r) => <option key={r} value={r}>{tv("r", r)}</option>)}
          </select>
        </Champ>
        <Champ label={t("langue")}>
          <select className={classeSaisie} value={f.langue} onChange={maj("langue")}>
            <option value="fr">{tv("l", "fr")}</option>
            <option value="ar">{tv("l", "ar")}</option>
          </select>
        </Champ>
      </div>
      {creer.isError && <Erreur message={texteErreur(creer.error)} />}
      <div className="flex justify-end gap-2 pt-2">
        <Bouton type="button" variante="discret" onClick={annuler}>{t("annuler")}</Bouton>
        <Bouton type="submit" variante="principal" chargement={creer.isPending}>{t("creer")}</Bouton>
      </div>
    </form>
  );
}
