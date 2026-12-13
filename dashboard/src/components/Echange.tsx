// Affichage d'un message de conversation : question de l'agriculteur ou réponse de l'assistant,
// avec photos, diagnostic, confiance, outils de l'agent et documents consultés (F1, F2, F3).
import { AlertTriangle, Bot, Check, ThumbsDown, ThumbsUp, User as IconeUser } from "lucide-react";
import { urlFichier } from "../lib/api";
import { date, duree } from "../lib/format";
import { useLangue, type Cle } from "../lib/i18n";
import type { Message } from "../lib/types";
import { Badge, cx, tonStatut } from "./ui";

export function Photos({ m }: { m: Message }) {
  if (!m.photos.length) return null;
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {m.photos.map((p) => (
        <a key={p.id} href={urlFichier(p.url)} target="_blank" rel="noreferrer" className="relative block">
          <img src={urlFichier(p.url)} alt="Photo envoyée par l'agriculteur"
            className="size-28 rounded-md border border-trait object-cover hover:opacity-90" loading="lazy" />
          {p.qualite_ok === false && (
            <span className="absolute bottom-1 start-1"><Badge ton="attention" icone={false}>floue</Badge></span>
          )}
        </a>
      ))}
    </div>
  );
}

export function OutilsAgent({ m }: { m: Message }) {
  const { t } = useLangue();
  if (!m.outils.length) return null;
  return (
    <div className="mt-4 border-t border-trait pt-3">
      <h3 className="mb-2 text-[13px] font-semibold">{t("ce_que_fait_agent")}</h3>
      <ol className="space-y-1.5 text-[13px]">
        {m.outils.map((o, i) => (
          <li key={i} className="flex gap-2">
            {o.succes ? <Check className="mt-0.5 size-4 shrink-0 text-bon" aria-label="OK" />
              : <AlertTriangle className="mt-0.5 size-4 shrink-0 text-critique" aria-label="échec" />}
            <span className="font-medium">{t(`outil_${o.outil}` as Cle)}</span>
            <span className="min-w-0 flex-1 truncate text-encre-2" title={o.resultat ?? ""} dir="auto">{o.resultat}</span>
            <span className="chiffres shrink-0 text-[12px] text-encre-3">{duree(o.duree_ms)}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function Sources({ m }: { m: Message }) {
  const { t } = useLangue();
  if (!m.sources.length) return null;
  return (
    <div className="mt-4 border-t border-trait pt-3">
      <h3 className="mb-2 text-[13px] font-semibold">{t("documents_consultes")}</h3>
      <ul className="space-y-2 text-[13px]">
        {m.sources.map((s, i) => (
          <li key={i} className="rounded-md bg-surface-2 p-2.5">
            <div className="text-[12px] font-medium">{s.source}{s.page ? ` · ${t("page")} ${s.page}` : ""}</div>
            {s.extrait && <p className="mt-1 line-clamp-3 text-encre-2" dir="auto">{s.extrait}</p>}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Un message dans le fil d'une conversation. */
export function MessageFil({ m }: { m: Message }) {
  const { t, tv, langue } = useLangue();
  const agriculteur = m.role === "user";
  return (
    <article className={cx("rounded-[10px] border p-4", agriculteur ? "border-trait bg-surface-2/60" : "border-trait bg-surface")}>
      <header className="mb-2 flex flex-wrap items-center gap-2 text-[13px]">
        <span className={cx("grid size-6 place-items-center rounded-full",
          agriculteur ? "bg-olive-pale text-olive" : "bg-bleu-pale text-bleu")}>
          {agriculteur ? <IconeUser className="size-3.5" aria-hidden /> : <Bot className="size-3.5" aria-hidden />}
        </span>
        <span className="font-semibold">{agriculteur ? t("vous") : t("assistant")}</span>
        <span className="chiffres text-encre-3">{date(m.created_at, langue)}</span>
        <span className="ms-auto flex flex-wrap gap-1.5">
          {m.diagnostic && <Badge ton="info" icone={false}>{m.diagnostic}</Badge>}
          {m.confiance !== null && (
            <Badge ton={m.confiance < 0.5 ? "attention" : "neutre"} icone={false}>{t("confiance")} {Math.round(m.confiance * 100)} %</Badge>
          )}
          {m.avis_utile !== null && m.avis_utile !== undefined && (
            <Badge ton={m.avis_utile ? "bon" : "critique"} icone={false}>
              {m.avis_utile ? <ThumbsUp className="size-3" aria-hidden /> : <ThumbsDown className="size-3" aria-hidden />}
              {m.avis_utile ? t("utile") : t("pas_utile")}
            </Badge>
          )}
          {m.verification && <Badge ton={tonStatut(m.verification.statut)}>{tv("s", m.verification.statut)}</Badge>}
        </span>
      </header>
      <p className="whitespace-pre-line text-[14px] leading-[1.65]" dir="auto">{m.contenu}</p>
      <Photos m={m} />
      {!agriculteur && <><OutilsAgent m={m} /><Sources m={m} /></>}
      {m.verification?.correction && (
        <div className="mt-4 rounded-md border border-bon/30 bg-bon-pale p-3 text-[13.5px]">
          <div className="mb-1 font-semibold text-bon">{t("correction")}{m.verification.expert_nom ? ` (${m.verification.expert_nom})` : ""}</div>
          <p className="whitespace-pre-line" dir="auto">{m.verification.correction}</p>
        </div>
      )}
    </article>
  );
}
