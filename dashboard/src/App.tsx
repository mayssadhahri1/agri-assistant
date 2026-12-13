import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { Chargement } from "./components/ui";
import { useAuth } from "./lib/auth";
import AssistantIA from "./pages/AssistantIA";
import Comptes from "./pages/Comptes";
import Conversations from "./pages/Conversations";
import Connexion from "./pages/Connexion";
import Documents from "./pages/Documents";
import Expert from "./pages/Expert";
import Journal from "./pages/Journal";
import Parcelles from "./pages/Parcelles";
import TableauDeBord from "./pages/TableauDeBord";

export default function App() {
  const { utilisateur, pret } = useAuth();
  if (!pret) return <Chargement plein />;
  if (!utilisateur) return <Connexion />;
  const admin = utilisateur.role === "admin";
  return (
    <Routes>
      <Route element={<Layout />}>
        {/* L'expert arrive directement sur sa file ; l'admin sur le tableau de bord */}
        <Route index element={admin ? <TableauDeBord /> : <Navigate to="/expert" replace />} />
        {admin && <>
          <Route path="comptes" element={<Comptes />} />
          <Route path="parcelles" element={<Parcelles />} />
          <Route path="conversations" element={<Conversations />} />
          <Route path="journal" element={<Journal />} />
          <Route path="assistant" element={<AssistantIA />} />
        </>}
        <Route path="documents" element={<Documents />} />
        <Route path="expert" element={<Expert />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
