# Start here

1. Open Terminal and run:

   cd ~/Desktop/deal-finder && claude

2. Paste this as your first message:

   Read CLAUDE.md and build the whole project end to end. Work autonomously, don't ask me questions, log decisions in DECISIONS.md, and only stop when you need something in HUMAN_TODO.md.

3. Within the first few minutes it will write HUMAN_TODO.md — a short list of signups/logins only you can do (eBay developer keys, GitHub/Supabase/Vercel logins, a free Gemini key, and your own email for logging in). Do those once, paste the keys where it says, then tell it "done" and leave it running.

4. If the session ever stops or you reopen it later, just say: "Resume from PROGRESS.md."

5. When it's finished and you're ready to hand it over, tell Claude Code: "Add my friend: <their email>" (or run `make add-user EMAIL=<their email>`). Then they open the link on their iPhone, Add to Home Screen, and enable notifications.
