import { BookmarkSimple, Gear, MagnifyingGlass, Tag as TagIcon } from "@phosphor-icons/react";
import type { Session } from "@supabase/supabase-js";
import { useCallback, useEffect, useMemo, useState } from "react";
import { fetchSearches, fetchSettings, saveSettings } from "./lib/api";
import { AppCtx, useToast, type AppState, type Tab } from "./lib/app";
import { supabase } from "./lib/supabase";
import type { SavedSearch, Settings as SettingsT } from "./lib/types";
import { Feed } from "./screens/Feed";
import { Saved } from "./screens/Saved";
import { Searches } from "./screens/Searches";
import { Settings } from "./screens/Settings";
import { SignIn } from "./screens/SignIn";

const TABS: { id: Tab; label: string; Icon: typeof TagIcon }[] = [
  { id: "deals", label: "Deals", Icon: TagIcon },
  { id: "searches", label: "Searches", Icon: MagnifyingGlass },
  { id: "saved", label: "Saved", Icon: BookmarkSimple },
  { id: "settings", label: "Settings", Icon: Gear },
];

export default function App() {
  const [session, setSession] = useState<Session | null | undefined>(undefined);

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data } = supabase.auth.onAuthStateChange((_e, s) => setSession(s));
    return () => data.subscription.unsubscribe();
  }, []);

  if (session === undefined) return null;
  if (!session) return <SignIn />;
  return <Shell session={session} />;
}

function Shell({ session }: { session: Session }) {
  const [tab, setTab] = useState<Tab>("deals");
  const [settings, setSettings] = useState<SettingsT | null>(null);
  const [searches, setSearches] = useState<SavedSearch[]>([]);
  const { show, node } = useToast();
  const userId = session.user.id;

  const reloadSearches = useCallback(async () => {
    setSearches(await fetchSearches());
  }, []);

  useEffect(() => {
    fetchSettings().then((s) => {
      setSettings(s);
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
      if (s && tz && s.timezone !== tz) saveSettings(userId, { timezone: tz }).catch(() => undefined);
    });
    reloadSearches().catch(() => undefined);
  }, [userId, reloadSearches]);

  const goTo = useCallback((t: Tab) => {
    setTab(t);
    document.querySelector(".screen")?.scrollTo({ top: 0 });
  }, []);

  const value: AppState = useMemo(
    () => ({
      userId,
      email: session.user.email ?? "",
      settings,
      setSettings,
      searches,
      reloadSearches,
      toast: show,
      goTo,
    }),
    [userId, session.user.email, settings, searches, reloadSearches, show, goTo],
  );

  return (
    <AppCtx.Provider value={value}>
      <div className="app">
        {tab === "deals" && <Feed />}
        {tab === "searches" && <Searches />}
        {tab === "saved" && <Saved />}
        {tab === "settings" && <Settings />}
        <nav className="tabbar" aria-label="Sections">
          {TABS.map(({ id, label, Icon }) => (
            <button key={id} aria-current={tab === id ? "page" : undefined} onClick={() => goTo(id)}>
              <Icon size={24} weight={tab === id ? "fill" : "regular"} />
              {label}
            </button>
          ))}
        </nav>
        {node}
      </div>
    </AppCtx.Provider>
  );
}
