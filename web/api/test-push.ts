// Vercel serverless function: sends a test notification to the signed-in user's devices.
// POST /api/test-push with "Authorization: Bearer <supabase access token>".
import * as wp from "web-push";

// web-push is CJS in v3 and ESM in v4: take whichever shape we got.
const webpush = ((wp as unknown as { default?: typeof wp }).default ?? wp) as typeof wp;

interface Req {
  method?: string;
  headers: Record<string, string | string[] | undefined>;
}
interface Res {
  status: (code: number) => Res;
  json: (body: unknown) => void;
}

const env = (k: string) => process.env[k] ?? "";

export default async function handler(req: Req, res: Res) {
  if (req.method !== "POST") return res.status(405).json({ error: "Use POST" });
  const auth = String(req.headers.authorization ?? "");
  const token = auth.replace(/^Bearer\s+/i, "");
  if (!token) return res.status(401).json({ error: "Sign in first" });

  const url = env("SUPABASE_URL");
  const userResp = await fetch(url + "/auth/v1/user", {
    headers: { apikey: env("SUPABASE_ANON_KEY"), Authorization: "Bearer " + token },
  });
  if (!userResp.ok) return res.status(401).json({ error: "Your sign-in expired. Sign out and back in." });
  const user = (await userResp.json()) as { id: string };

  const service = env("SUPABASE_SERVICE_ROLE_KEY");
  const subsResp = await fetch(
    url + "/rest/v1/push_subscriptions?select=id,endpoint,keys&user_id=eq." + encodeURIComponent(user.id),
    { headers: { apikey: service, Authorization: "Bearer " + service } },
  );
  const subs = (await subsResp.json()) as { id: string; endpoint: string; keys: { p256dh: string; auth: string } }[];

  webpush.setVapidDetails(env("VAPID_SUBJECT"), env("VAPID_PUBLIC_KEY"), env("VAPID_PRIVATE_KEY"));
  let sent = 0;
  const errors: string[] = [];
  for (const s of subs) {
    try {
      await webpush.sendNotification(
        { endpoint: s.endpoint, keys: s.keys },
        JSON.stringify({
          title: "Snag is set up",
          body: "This is what a deal alert looks like. Tap it to open your deals.",
          url: "/",
          tag: "snag-test",
        }),
        { TTL: 600, urgency: "high" },
      );
      sent++;
    } catch (e) {
      const code = (e as { statusCode?: number }).statusCode;
      if (code === 404 || code === 410) {
        await fetch(url + "/rest/v1/push_subscriptions?id=eq." + s.id, {
          method: "DELETE",
          headers: { apikey: service, Authorization: "Bearer " + service },
        });
      } else {
        errors.push(String(code ?? (e as Error).message));
      }
    }
  }
  if (!sent && errors.length) return res.status(502).json({ error: "The push service refused it (" + errors.join(", ") + ")" });
  return res.status(200).json({ sent });
}
