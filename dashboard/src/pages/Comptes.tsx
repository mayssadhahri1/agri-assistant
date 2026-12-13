// F6 : gestion des comptes — valider / refuser les inscriptions, créer, modifier, changer le mot de passe,
// désactiver / réactiver et supprimer un compte.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Check, KeyRound, Pencil, RotateCcw, Search, Trash2, UserPlus, X } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import {
  Avatar, Badge, Bouton, Champ, Chargement, Confirmation, cx, classeSaisie, EnTete, Erreur, Fenetre, MenuActions,
  Notification, Onglets, tonStatut, Vide,
} from "../components/ui";
import { api, texteErreur } from "../lib/api";
import { useAuth } from "../lib/auth";
import { ilYA, jour, nombre } from "../lib/format";
import { useLangue } from "../lib/i18n";
import type { Compte, Role, StatutCompte, Utilisateur } from "../lib/types";
import { useNotification } from "../lib/useNotification";

type Filtre = "tous" | StatutCompte;
type Fenetres = { type: "creer" } | { type: "modifier" | "mdp" | "supprimer"; compte: Compte } | null;

export default function Comptes() {
  const { t, tv, langue } = useLangue();
  const { utilisateur: moi } = useAuth();
  const client = useQueryClient();
  const { message, notifier } = useNotification();
  const [filtre, setFiltre] = useState<Filtre>("en_attente");
  const [recherche, setRecherche] = useState("");
  const [fenetre, setFenetre] = useState<Fenetres>(null);

  // On charge tous les comptes une fois : les onglets et la recherche filtrent dans le navigateur
  const comptes = useQuery({ queryKey: ["comptes"], queryFn: () => api<Compte[]>("/admin/users") });
  const rafraichir = () => {
    client.invalidateQueries({ queryKey: ["comptes"] });
    client.invalidateQueries({ queryKey: ["stats"] });
  };

  const action = useMutation({
    mutationFn: ({ id, quoi }: { id: number; quoi: "valider" | "refuser" | "desactiver" | "reactiver" }) =>
      api<Utilisateur>(`/admin/users/${id}/${quoi}`, { method: "PATCH" }),
    onSuccess: () => { rafraichir(); notifier(t("fait")); },
  });
  const suppression = useMutation({
    mutationFn: (id: number) => api<void>(`/admin/users/${id}`, { method: "DELETE" }),
    onSuccess: () => { rafraichir(); setFenetre(null); notifier(t("fait")); },
  });

  const liste = useMemo(() => {
    const q = recherche.trim().toLowerCase();
    return (comptes.data ?? []).filter((u) =>
      (filtre === "tous" || u.statut === filtre) &&
      (!q || [u.nom, u.email, u.telephone].some((v) => v?.toLowerCase().includes(q))));
  }, [comptes.data, filtre, recherche]);

  const compter = (s: Filtre) => (comptes.data ?? []).filter((u) => s === "tous" || u.statut === s).length;
  const fin = () => { setFenetre(null); rafraichir(); notifier(t("fait")); };

  return (
    <>
      <EnTete titre={t("cp_titre")} sousTitre={t("cp_sous_titre")}
        actions={<Bouton variante="principal" onClick={() => setFenetre({ type: "creer" })}>
          <UserPlus className="size-4" aria-hidden />{t("cp_creer")}</Bouton>} />

      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <Onglets<Filtre> valeur={filtre} changer={setFiltre} choix={[
          { valeur: "en_attente", label: tv("s", "en_attente"), nombre: compter("en_attente") },
          { valeur: "valide", label: tv("s", "valide"), nombre: compter("valide") },
          { valeur: "refuse", label: tv("s", "refuse"), nombre: compter("refuse") },
          { valeur: "tous", label: t("tous"), nombre: compter("tous") },
        ]} />
        <div className="relative mb-2 w-full sm:w-72">
          <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-encre-3" aria-hidden />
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
                  <th className="px-5 py-3 text-start font-medium">{t("activite")}</th>
                  <th className="px-5 py-3 text-start font-medium">{t("inscrit")}</th>
                  <th className="px-5 py-3"><span className="sr-only">{t("actions")}</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-trait">
                {liste.map((u) => {
                  const enCours = action.isPending && action.variables?.id === u.id;
                  const soiMeme = u.id === moi?.id;
                  const protege = soiMeme || u.role === "admin";
                  return (
                    <tr key={u.id} className={cx("transition-colors hover:bg-surface-2/60", !u.actif && "text-encre-2")}>
                      <td className="px-5 py-3">
                        <div className="flex items-center gap-3">
                          <Avatar nom={u.nom} />
                          <div>
                            <div className="whitespace-nowrap font-medium text-encre">{u.nom}</div>
                            <div className="text-[12px] text-encre-3">{tv("l", u.langue)}</div>
                          </div>
                        </div>
                      </td>
                      <td className="px-5 py-3" dir="ltr">
                        <div className="text-start">{u.email ?? "—"}</div>
                        {u.telephone && <div className="text-start text-[12px] text-encre-2">{u.telephone}</div>}
                      </td>
                      <td className="px-5 py-3">{tv("r", u.role)}</td>
                      <td className="px-5 py-3">
                        <div className="flex flex-wrap gap-1">
                          <Badge ton={tonStatut(u.statut)}>{tv("s", u.statut)}</Badge>
                          {!u.actif && <Badge ton="neutre">{t("desactive")}</Badge>}
                        </div>
                      </td>
                      <td className="px-5 py-3 whitespace-nowrap">
                        <div className="chiffres">{nombre(u.nb_parcelles, langue)} {t(u.nb_parcelles === 1 ? "parcelle_1" : "parcelles_n")}, {nombre(u.nb_questions, langue)} {t(u.nb_questions === 1 ? "question_1" : "questions_n")}</div>
                        <div className="text-[12px] text-encre-3">
                          {u.derniere_activite ? ilYA(u.derniere_activite, langue) : u.role === "agriculteur" ? t("jamais") : ""}
                        </div>
                      </td>
                      <td className="chiffres px-5 py-3 whitespace-nowrap text-encre-2">{jour(u.created_at, langue)}</td>
                      <td className="px-5 py-3">
                        <div className="flex items-center justify-end gap-1.5">
                          {u.statut === "en_attente" && (<>
                            <Bouton petit variante="principal" chargement={enCours && action.variables?.quoi === "valider"}
                              onClick={() => action.mutate({ id: u.id, quoi: "valider" })}>
                              <Check className="size-4" aria-hidden />{t("valider")}</Bouton>
                            <Bouton petit variante="danger" chargement={enCours && action.variables?.quoi === "refuser"}
                              onClick={() => action.mutate({ id: u.id, quoi: "refuser" })}>
                              <X className="size-4" aria-hidden />{t("refuser")}</Bouton>
                          </>)}
                          <MenuActions label={`${t("plus_actions")} : ${u.nom}`} actions={[
                            { label: t("cp_modifier"), icone: Pencil, onClick: () => setFenetre({ type: "modifier", compte: u }) },
                            { label: t("cp_mdp"), icone: KeyRound, onClick: () => setFenetre({ type: "mdp", compte: u }) },
                            ...(!protege && u.statut === "valide" ? [u.actif
                              ? { label: t("desactiver"), icone: Ban, onClick: () => action.mutate({ id: u.id, quoi: "desactiver" }) }
                              : { label: t("reactiver"), icone: RotateCcw, onClick: () => action.mutate({ id: u.id, quoi: "reactiver" }) }] : []),
                            ...(!protege ? [{ label: t("cp_supprimer"), icone: Trash2, danger: true,
                              onClick: () => setFenetre({ type: "supprimer", compte: u }) }] : []),
                          ]} />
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

      <Fenetre ouverte={fenetre?.type === "creer" || fenetre?.type === "modifier"}
        titre={fenetre?.type === "modifier" ? t("cp_modifier") : t("cp_creer")} fermer={() => setFenetre(null)}>
        {(fenetre?.type === "creer" || fenetre?.type === "modifier") && (
          <FormulaireCompte compte={fenetre.type === "modifier" ? fenetre.compte : null}
            roleBloque={fenetre.type === "modifier" && fenetre.compte.role === "admin"}
            fin={fin} annuler={() => setFenetre(null)} />
        )}
      </Fenetre>
      <Fenetre ouverte={fenetre?.type === "mdp"} titre={t("cp_mdp")} fermer={() => setFenetre(null)}>
        {fenetre?.type === "mdp" && <FormulaireMotDePasse compte={fenetre.compte} fin={fin} annuler={() => setFenetre(null)} />}
      </Fenetre>
      <Confirmation ouverte={fenetre?.type === "supprimer"} titre={t("cp_supprimer")}
        texte={t("cp_supprimer_texte")} conseil={t("cp_supprimer_conseil")}
        motCle={fenetre?.type === "supprimer" ? fenetre.compte.nom : undefined}
        enCours={suppression.isPending} erreur={suppression.isError ? texteErreur(suppression.error) : null}
        annuler={() => { setFenetre(null); suppression.reset(); }}
        confirmer={() => fenetre?.type === "supprimer" && suppression.mutate(fenetre.compte.id)} />
      <Notification message={message} />
    </>
  );
}

function FormulaireCompte({ compte, roleBloque, fin, annuler }:
  { compte: Compte | null; roleBloque: boolean; fin: () => void; annuler: () => void }) {
  const { t, tv } = useLangue();
  const [f, setF] = useState({
    nom: compte?.nom ?? "", email: compte?.email ?? "", telephone: compte?.telephone ?? "", password: "",
    role: (compte?.role ?? "expert") as Role, langue: compte?.langue ?? "fr",
  });
  const envoi = useMutation({
    mutationFn: () => {
      const corps = { nom: f.nom, email: f.email || null, telephone: f.telephone || null, role: f.role, langue: f.langue };
      return compte
        ? api<Utilisateur>(`/admin/users/${compte.id}`, { method: "PATCH", body: JSON.stringify(corps) })
        : api<Utilisateur>("/admin/users", { method: "POST", body: JSON.stringify({ ...corps, password: f.password }) });
    },
    onSuccess: fin,
  });
  const maj = (cle: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [cle]: e.target.value });

  return (
    <form onSubmit={(e: FormEvent) => { e.preventDefault(); envoi.mutate(); }} className="space-y-4">
      {!compte && <p className="text-sm text-encre-2">{t("cp_creer_texte")}</p>}
      <Champ label={t("nom")}><input className={classeSaisie} value={f.nom} onChange={maj("nom")} required minLength={2} /></Champ>
      <div className="grid gap-4 sm:grid-cols-2">
        <Champ label={t("email")}><input className={classeSaisie} type="email" dir="ltr" value={f.email} onChange={maj("email")} /></Champ>
        <Champ label={t("telephone")}><input className={classeSaisie} dir="ltr" value={f.telephone} onChange={maj("telephone")} /></Champ>
      </div>
      {!compte && (
        <Champ label={t("mot_de_passe")} aide="8 caractères minimum, avec une lettre et un chiffre">
          <input className={classeSaisie} type="password" dir="ltr" value={f.password} onChange={maj("password")} required minLength={8} autoComplete="new-password" />
        </Champ>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <Champ label={t("role")}>
          <select className={classeSaisie} value={f.role} onChange={maj("role")} disabled={roleBloque}>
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
      {envoi.isError && <Erreur message={texteErreur(envoi.error)} />}
      <div className="flex justify-end gap-2 pt-2">
        <Bouton type="button" variante="discret" onClick={annuler}>{t("annuler")}</Bouton>
        <Bouton type="submit" variante="principal" chargement={envoi.isPending}>{compte ? t("enregistrer") : t("creer")}</Bouton>
      </div>
    </form>
  );
}

function FormulaireMotDePasse({ compte, fin, annuler }: { compte: Compte; fin: () => void; annuler: () => void }) {
  const { t } = useLangue();
  const [mdp, setMdp] = useState("");
  const envoi = useMutation({
    mutationFn: () => api(`/admin/users/${compte.id}/mot-de-passe`, {
      method: "POST", body: JSON.stringify({ nouveau_mot_de_passe: mdp }),
    }),
    onSuccess: fin,
  });
  return (
    <form onSubmit={(e: FormEvent) => { e.preventDefault(); envoi.mutate(); }} className="space-y-4">
      <div className="flex items-center gap-3 rounded-md bg-surface-2 px-3 py-2.5">
        <Avatar nom={compte.nom} petit />
        <span className="font-medium">{compte.nom}</span>
      </div>
      <p className="text-sm text-encre-2">{t("cp_mdp_texte")}</p>
      <Champ label={t("cp_mdp")} aide="8 caractères minimum, avec une lettre et un chiffre">
        <input className={classeSaisie} type="text" dir="ltr" value={mdp} onChange={(e) => setMdp(e.target.value)}
          required minLength={8} autoComplete="new-password" />
      </Champ>
      {envoi.isError && <Erreur message={texteErreur(envoi.error)} />}
      <div className="flex justify-end gap-2 pt-2">
        <Bouton type="button" variante="discret" onClick={annuler}>{t("annuler")}</Bouton>
        <Bouton type="submit" variante="principal" chargement={envoi.isPending}>{t("enregistrer")}</Bouton>
      </div>
    </form>
  );
}
