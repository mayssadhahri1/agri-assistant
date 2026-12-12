import { Loader2 } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { classeSaisie, Erreur } from "../components/ui";
import { ErreurApi } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useLangue } from "../lib/i18n";

/** Courbes de niveau d'un relief (terrasses d'oliviers) : un dessin calculé, sans image. */
function CourbesDeNiveau() {
  const chemins = useMemo(() => {
    const centres = [[150, 250], [500, 640]];
    const liste: string[] = [];
    centres.forEach(([cx, cy], k) => {
      for (let i = 1; i <= 11; i++) {
        const r = i * 30 + k * 8;
        const pts: string[] = [];
        for (let a = 0; a <= 64; a++) {
          const ang = (a / 64) * Math.PI * 2;
          // petites ondulations pour imiter un vrai relief
          const d = r * (1 + 0.09 * Math.sin(ang * 3 + i * 0.7 + k) + 0.05 * Math.cos(ang * 5 - i * 0.4));
          pts.push(`${(cx + Math.cos(ang) * d * 1.25).toFixed(1)},${(cy + Math.sin(ang) * d).toFixed(1)}`);
        }
        liste.push(`M${pts.join("L")}Z`);
      }
    });
    return liste;
  }, []);
  return (
    <svg viewBox="0 0 600 900" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 h-full w-full" aria-hidden>
      {chemins.map((d, i) => (
        <path key={i} d={d} fill="none" stroke="#a7c080" strokeOpacity={i % 11 === 0 ? 0.45 : 0.13} strokeWidth={i % 11 === 0 ? 1.3 : 1} />
      ))}
      <circle cx="500" cy="640" r="5" fill="#5b8fd6" />
      <circle cx="500" cy="640" r="13" fill="none" stroke="#5b8fd6" strokeOpacity="0.5" />
    </svg>
  );
}

export default function Connexion() {
  const { connecter } = useAuth();
  const { t, changer } = useLangue();
  const [identifiant, setIdentifiant] = useState("");
  const [motDePasse, setMotDePasse] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [enCours, setEnCours] = useState(false);

  const envoyer = async (e: FormEvent) => {
    e.preventDefault();
    setErreur(null);
    setEnCours(true);
    try {
      await connecter(identifiant.trim(), motDePasse);
    } catch (err) {
      const message = err instanceof ErreurApi ? err.message : String(err);
      setErreur(message === "role_agriculteur" ? t("connexion_refusee_role") : message);
    } finally {
      setEnCours(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-[minmax(0,1fr)_minmax(440px,560px)]">
      {/* Côté visuel : relief en courbes de niveau, nom du projet */}
      <div className="relative hidden overflow-hidden bg-nav text-nav-actif lg:flex lg:flex-col lg:justify-between lg:p-12">
        <CourbesDeNiveau />
        <div className="relative flex items-center gap-3">
          <img src="/olivier.svg" alt="" className="size-10" />
          <span className="text-[16px] font-semibold">{t("app_nom")}</span>
        </div>
        <div className="relative max-w-lg">
          <p className="text-[34px] font-semibold leading-[1.15] tracking-[-0.02em]">{t("connexion_accroche")}</p>
          <p className="mt-4 max-w-md text-[15px] leading-relaxed text-nav-texte">{t("connexion_description")}</p>
          <p className="mt-10 text-[12.5px] text-nav-texte/70">École Polytechnique de Sousse, 2026–2027</p>
        </div>
      </div>

      <div className="flex flex-col bg-surface px-6 py-8 sm:px-16">
        <div className="flex items-center justify-between">
          <img src="/olivier.svg" alt="" className="size-9 lg:invisible" />
          <button onClick={changer} className="rounded-md px-3 py-1.5 text-[13.5px] font-medium text-encre-2 hover:bg-surface-2 hover:text-encre">
            {t("langue_autre")}
          </button>
        </div>
        <div className="mx-auto my-auto w-full max-w-[380px] py-12">
          <h1 className="text-[26px] font-semibold tracking-[-0.015em]">{t("connexion_titre")}</h1>
          <p className="mt-2 text-encre-2">{t("connexion_texte")}</p>
          <form onSubmit={envoyer} className="mt-9 space-y-5">
            <label className="block">
              <span className="mb-1.5 block text-[13px] font-medium">{t("identifiant")}</span>
              <input className={classeSaisie + " h-11"} value={identifiant} onChange={(e) => setIdentifiant(e.target.value)}
                autoComplete="username" required autoFocus dir="ltr" />
            </label>
            <label className="block">
              <span className="mb-1.5 block text-[13px] font-medium">{t("mot_de_passe")}</span>
              <input className={classeSaisie + " h-11"} type="password" value={motDePasse} onChange={(e) => setMotDePasse(e.target.value)}
                autoComplete="current-password" required dir="ltr" />
            </label>
            {erreur && <Erreur message={erreur} />}
            <button type="submit" disabled={enCours}
              className="flex h-11 w-full items-center justify-center gap-2 rounded-md bg-olive text-[14.5px] font-medium text-white transition-colors hover:bg-olive-fonce disabled:opacity-60 dark:text-fond">
              {enCours && <Loader2 className="size-4 animate-spin" aria-hidden />}
              {enCours ? t("connexion_en_cours") : t("se_connecter")}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
