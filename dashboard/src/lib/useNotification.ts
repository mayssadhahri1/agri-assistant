// Petit message temporaire (« Enregistré ») après une action réussie.
import { useCallback, useEffect, useRef, useState } from "react";

export function useNotification(dureeMs = 2600) {
  const [message, setMessage] = useState<string | null>(null);
  const minuteur = useRef<ReturnType<typeof setTimeout>>(undefined);
  const notifier = useCallback((m: string) => {
    setMessage(m);
    clearTimeout(minuteur.current);
    minuteur.current = setTimeout(() => setMessage(null), dureeMs);
  }, [dureeMs]);
  useEffect(() => () => clearTimeout(minuteur.current), []);
  return { message, notifier };
}
