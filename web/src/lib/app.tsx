import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";
import type { SavedSearch, Settings } from "./types";

export interface AppState {
  userId: string;
  email: string;
  settings: Settings | null;
  setSettings: (s: Settings) => void;
  searches: SavedSearch[];
  reloadSearches: () => Promise<void>;
  toast: (message: string, undo?: () => void) => void;
  goTo: (tab: Tab) => void;
}

export type Tab = "deals" | "searches" | "saved" | "settings";

export const AppCtx = createContext<AppState | null>(null);

export function useApp(): AppState {
  const v = useContext(AppCtx);
  if (!v) throw new Error("AppCtx missing");
  return v;
}

export function useToast() {
  const [toast, setToast] = useState<{ message: string; undo?: () => void; key: number } | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const show = useCallback((message: string, undo?: () => void) => {
    window.clearTimeout(timer.current);
    setToast({ message, undo, key: Date.now() });
    timer.current = window.setTimeout(() => setToast(null), undo ? 5000 : 2600);
  }, []);
  const node: ReactNode = toast ? (
    <div className="toast" role="status" key={toast.key}>
      <span>{toast.message}</span>
      {toast.undo && (
        <button
          onClick={() => {
            toast.undo?.();
            setToast(null);
          }}
        >
          Undo
        </button>
      )}
    </div>
  ) : null;
  return { show, node };
}
