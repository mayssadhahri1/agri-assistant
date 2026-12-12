// Types des réponses du backend FastAPI (voir backend/app/schemas.py)
export type Role = "agriculteur" | "expert" | "admin";
export type Langue = "fr" | "ar";
export type StatutCompte = "en_attente" | "valide" | "refuse";
export type StatutExpert = "en_attente" | "valide" | "corrige" | "rejete";
export type Culture = "olivier" | "tomate" | "ble" | "agrumes" | "palmier_dattier" | "autre";
export type Saison = "printemps" | "ete" | "automne" | "hiver" | "toute_annee";

export interface Utilisateur {
  id: number;
  nom: string;
  email: string | null;
  telephone: string | null;
  role: Role;
  langue: Langue;
  actif: boolean;
  statut: StatutCompte;
  valide_le: string | null;
  created_at: string;
}

export interface Jeton {
  access_token: string;
  token_type: string;
  user: Utilisateur;
}

export interface Stats {
  comptes: { total: number; par_statut: Record<string, number>; par_role: Record<string, number> };
  parcelles: { total: number; par_culture: Record<string, number> };
  conversations: number;
  questions: { total: number; par_langue: Record<string, number>; reponses_assistant: number };
  photos: { total: number; a_reprendre: number; taux_qualite_ok: number | null };
  satisfaction: { nb_avis: number; taux_utile: number | null };
  expert: Record<StatutExpert, number>;
  assistant: {
    temps_moyen_s: number | null;
    temps_max_s: number | null;
    questions_sans_reponse: number;
    maladies_frequentes: { diagnostic: string; nombre: number }[];
    outils: { outil: string; appels: number; echecs: number; duree_moyenne_ms: number | null }[];
  };
  documents: number;
}

export interface EtatAssistant {
  ollama: boolean;
  modele: string;
  modele_installe: boolean;
  modeles: string[];
  rag: boolean;
  rag_extraits: number;
  rag_erreur: string | null;
  voix_entree: boolean;
  voix_lecture: boolean;
  agent: string;
  modele_maladies: boolean;
}

export interface Photo {
  id: number;
  url: string;
  qualite_ok: boolean | null;
}

export interface Message {
  id: number;
  conversation_id: number;
  role: "user" | "assistant";
  contenu: string;
  langue: Langue | null;
  diagnostic: string | null;
  confiance: number | null;
  created_at: string;
  photos: Photo[];
  sources: { source: string | null; page: number | null; extrait: string | null }[];
  outils: { outil: string; succes: boolean; resultat: string | null; duree_ms: number | null }[];
}

export interface Dossier {
  id: number;
  statut: StatutExpert;
  motif: "confiance_basse" | "avis_negatif" | null;
  created_at: string;
  culture: string | null;
  question: Message | null;
  reponse: Message;
  avis: { utile: boolean; commentaire: string | null; created_at: string }[];
  correction: string | null;
  expert_nom: string | null;
  traite_le: string | null;
}

export interface Document {
  id: number;
  titre: string;
  fichier: string;
  type: "pdf" | "docx" | "web";
  culture: string | null;
  theme: string | null;
  langue: Langue | null;
  region: string | null;
  saison: string | null;
  statut: "en_attente" | "indexe" | "erreur";
  nb_chunks: number;
  uploaded_by: number | null;
  created_at: string;
}

export interface Resultat {
  source: string;
  page: number | null;
  extrait: string;
  culture: string | null;
  distance: number | null;
  score_bm25: number | null;
  score: number;
}
