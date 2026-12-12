// F8 : tableau de bord de l'administrateur — indicateurs, chaîne de l'agent, graphiques, état du système.
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, XCircle } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import ChaineAgent from "../components/ChaineAgent";
import { BarresH, Repartition } from "../components/Graphiques";
import { Chargement, cx, EnTete, Erreur, Panneau, PanneauGraphique } from "../components/ui";
import { api, texteErreur } from "../lib/api";
import { duree, nombre, pourcent } from "../lib/format";
import { useLangue } from "../lib/i18n";
import type { EtatAssistant, Stats } from "../lib/types";

export default function TableauDeBord() {
  const { t, tv, langue } = useLangue();
  const stats = useQuery({ queryKey: ["stats"], queryFn: () => api<Stats>("/admin/stats"), refetchInterval: 30_000 });
  const etat = useQuery({ queryKey: ["etat"], queryFn: () => api<EtatAssistant>("/assistant/etat"), refetchInterval: 30_000 });

  if (stats.isPending) return <Chargement />;
  if (stats.isError) return <Erreur message={texteErreur(stats.error)} reessayer={() => stats.refetch()} />;
  const s = stats.data;
  const n = (v: number | null | undefined) => nombre(v, langue);
  const aVerifier = s.expert.en_attente ?? 0;
  const enAttente = s.comptes.par_statut.en_attente ?? 0;
  const lent = (s.assistant.temps_moyen_s ?? 0) > 20;

  // État global du système, affiché en haut à droite
  const services = etat.data ? [etat.data.ollama, etat.data.modele_installe, etat.data.rag, etat.data.voix_entree && etat.data.voix_lecture,
    etat.data.modele_maladies] : [];
  const enPanne = services.filter((ok) => !ok).length;
  const heure = new Intl.DateTimeFormat(langue === "ar" ? "ar-TN" : "fr-FR", { hour: "2-digit", minute: "2-digit" })
    .format(stats.dataUpdatedAt || Date.now());

  return (
    <>
      <EnTete titre={t("td_titre")} sousTitre={t("td_sous_titre")} actions={etat.data && (
        <a href="#systeme" className={cx("inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-[13px] font-medium",
          enPanne ? "border-critique/30 bg-critique-pale text-critique" : "border-trait bg-surface text-encre-2")}>
          <span className={cx("size-2 rounded-full", enPanne ? "bg-critique" : "bg-bon")} aria-hidden />
          {enPanne ? `${enPanne} ${t("systeme_ko")}` : t("systeme_ok")}
          <span className="chiffres text-encre-3">{t("maj")} {heure}</span>
        </a>
      )} />

      {/* Indicateurs principaux : une seule bande, séparée par des filets */}
      <section className="grid overflow-hidden rounded-[10px] border border-trait bg-surface shadow-panneau sm:grid-cols-2 lg:grid-cols-4">
        <Kpi label={t("k_comptes")} valeur={n(s.comptes.total)} precision={enAttente
          ? <Link to="/comptes" className="font-medium text-attention underline-offset-2 hover:underline">{n(enAttente)} {t("k_en_attente")}</Link>
          : `0 ${t("k_en_attente")}`} />
        <Kpi label={t("k_questions")} valeur={n(s.questions.total)}
          precision={`${n(s.assistant.questions_sans_reponse)} ${t("k_sans_reponse")}`} />
        <Kpi label={t("k_satisfaction")} valeur={pourcent(s.satisfaction.taux_utile, langue)}
          precision={`${n(s.satisfaction.nb_avis)} ${t("k_avis")}`} />
        <Kpi label={t("k_temps")} alerte={lent}
          valeur={s.assistant.temps_moyen_s === null ? "—" : duree(s.assistant.temps_moyen_s * 1000)}
          precision={<span title={t("k_objectif")}>{t("k_max")} {s.assistant.temps_max_s === null ? "—" : duree(s.assistant.temps_max_s * 1000)}, {t("k_objectif_court")}</span>} />
      </section>

      {/* La chaîne de l'agent */}
      <Panneau className="mt-5" titre={t("chaine_titre")} sousTitre={t("chaine_texte")} corps="px-5 pb-5 pt-6">
        <ChaineAgent outils={s.assistant.outils} />
      </Panneau>

      <div className="mt-5 grid gap-5 lg:grid-cols-12">
        <PanneauGraphique titre={t("g_maladies")} className="lg:col-span-8">
          {(tableau) => (
            <div className="pt-1">
              <BarresH tableau={tableau} titreTableau={t("g_maladies")} format={n}
                lignes={s.assistant.maladies_frequentes.map((m) => ({ label: m.diagnostic, valeur: m.nombre }))} />
            </div>
          )}
        </PanneauGraphique>

        {/* État du système */}
        <Panneau titre={t("etat_systeme")} className="scroll-mt-6 lg:col-span-4" corps="px-5 pb-3 pt-2">
          <div id="systeme" />
          {etat.isPending ? <Chargement /> : etat.isError ? (
            <Erreur message={texteErreur(etat.error)} reessayer={() => etat.refetch()} />
          ) : (
            <ul className="divide-y divide-trait text-[13.5px]">
              <LigneEtat ok={etat.data.ollama} label={t("ollama")} valeur={etat.data.ollama ? t("ok") : t("ko")} />
              <LigneEtat ok={etat.data.modele_installe} label={t("modele_vlm")} valeur={etat.data.modele} ltr />
              <LigneEtat ok={etat.data.rag} label={t("base_documents")}
                valeur={etat.data.rag ? `${n(etat.data.rag_extraits)} ${t("extraits")}` : (etat.data.rag_erreur ?? t("ko"))} />
              <LigneEtat ok={etat.data.voix_entree && etat.data.voix_lecture} label={t("voix")}
                valeur={`Whisper ${etat.data.voix_entree ? "✓" : "✗"}  TTS ${etat.data.voix_lecture ? "✓" : "✗"}`} ltr />
              <LigneEtat ok={etat.data.modele_maladies} label={t("modele_maladies")}
                valeur={etat.data.modele_maladies ? t("installe") : t("absent")} />
              <LigneEtat ok={etat.data.agent === "langgraph"} label={t("moteur_agent")} valeur={etat.data.agent} ltr />
            </ul>
          )}
        </Panneau>

        <PanneauGraphique titre={t("g_langues")} className="lg:col-span-4">
          {(tableau) => (
            <Repartition tableau={tableau} titreTableau={t("g_langues")} parts={[
              { label: tv("l", "fr"), valeur: s.questions.par_langue.fr ?? 0, couleur: "var(--serie-1)" },
              { label: tv("l", "ar"), valeur: s.questions.par_langue.ar ?? 0, couleur: "var(--serie-2)" },
            ]} />
          )}
        </PanneauGraphique>
        <PanneauGraphique titre={t("g_expert")} className="lg:col-span-4" action={aVerifier ? (
          <Link to="/expert" className="text-[13px] font-medium text-bleu hover:underline">{n(aVerifier)} {t("s_en_attente").toLowerCase()}</Link>
        ) : null}>
          {(tableau) => (
            <Repartition tableau={tableau} titreTableau={t("g_expert")} parts={[
              { label: tv("s", "en_attente"), valeur: s.expert.en_attente ?? 0, couleur: "var(--serie-4)" },
              { label: tv("s", "valide"), valeur: s.expert.valide ?? 0, couleur: "var(--serie-3)" },
              { label: tv("s", "corrige"), valeur: s.expert.corrige ?? 0, couleur: "var(--serie-1)" },
              { label: tv("s", "rejete"), valeur: s.expert.rejete ?? 0, couleur: "var(--serie-2)" },
            ]} />
          )}
        </PanneauGraphique>
        <PanneauGraphique titre={t("g_photos")} className="lg:col-span-4">
          {(tableau) => (
            <Repartition tableau={tableau} titreTableau={t("g_photos")} parts={[
              { label: t("photos_ok"), valeur: s.photos.total - s.photos.a_reprendre, couleur: "var(--serie-3)" },
              { label: t("photos_a_reprendre"), valeur: s.photos.a_reprendre, couleur: "var(--serie-2)" },
            ]} />
          )}
        </PanneauGraphique>

        <PanneauGraphique titre={t("g_cultures")} className="lg:col-span-4">
          {(tableau) => (
            <BarresH tableau={tableau} titreTableau={t("g_cultures")} format={n} couleur="var(--serie-3)"
              lignes={Object.entries(s.parcelles.par_culture).sort((a, b) => b[1] - a[1])
                .map(([c, v]) => ({ label: tv("c", c), valeur: v }))} />
          )}
        </PanneauGraphique>
        <PanneauGraphique titre={t("g_roles")} className="lg:col-span-4">
          {(tableau) => (
            <BarresH tableau={tableau} titreTableau={t("g_roles")} format={n}
              lignes={Object.entries(s.comptes.par_role).sort((a, b) => b[1] - a[1])
                .map(([r, v]) => ({ label: tv("r", r), valeur: v }))} />
          )}
        </PanneauGraphique>
        <Panneau titre={t("inventaire")} className="lg:col-span-4" corps="px-5 pb-3 pt-2">
          <dl className="divide-y divide-trait text-[13.5px]">
            <LigneInventaire label={t("k_parcelles")} valeur={n(s.parcelles.total)} />
            <LigneInventaire label={t("k_conversations")} valeur={n(s.conversations)} />
            <LigneInventaire label={t("k_documents")} valeur={<Link to="/documents" className="hover:text-bleu hover:underline">{n(s.documents)}</Link>} />
            <LigneInventaire label={t("k_dossiers")} valeur={<Link to="/expert" className={cx("hover:underline", aVerifier > 0 && "text-attention")}>{n(aVerifier)}</Link>} />
          </dl>
        </Panneau>
      </div>
    </>
  );
}

function Kpi({ label, valeur, precision, alerte }: { label: string; valeur: ReactNode; precision?: ReactNode; alerte?: boolean }) {
  return (
    <div className="border-trait p-5 [&:not(:last-child)]:border-b sm:[&:nth-child(odd)]:border-e lg:border-b-0 lg:[&:not(:last-child)]:border-e">
      <div className="text-[13px] text-encre-2">{label}</div>
      <div className={cx("chiffres mt-2 text-[30px] font-semibold leading-none tracking-[-0.02em]", alerte && "text-critique")}>{valeur}</div>
      {precision && <div className="mt-2.5 text-[13px] text-encre-2">{precision}</div>}
    </div>
  );
}

function LigneEtat({ ok, label, valeur, ltr }: { ok: boolean; label: string; valeur: string; ltr?: boolean }) {
  return (
    <li className="flex items-center gap-2.5 py-2.5">
      {ok ? <CheckCircle2 className="size-4 shrink-0 text-bon" aria-label="OK" />
        : <XCircle className="size-4 shrink-0 text-critique" aria-label="KO" />}
      <span className="flex-1">{label}</span>
      <span className="max-w-[55%] truncate text-end text-encre-2" dir={ltr ? "ltr" : undefined} title={valeur}>{valeur}</span>
    </li>
  );
}

function LigneInventaire({ label, valeur }: { label: string; valeur: ReactNode }) {
  return (
    <div className="flex items-center justify-between py-2.5">
      <dt className="text-encre-2">{label}</dt>
      <dd className="chiffres font-semibold">{valeur}</dd>
    </div>
  );
}
