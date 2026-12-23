PY := .venv/bin/python

.PHONY: install test dry-run run migrate auth deploy secrets add-user reset-password screenshots launchd-install launchd-uninstall

install:            ## python venv + web deps
	python3 -m venv .venv && $(PY) -m pip install -q -r requirements.txt
	cd web && npm install

test:               ## unit tests (job + web)
	$(PY) -m pytest job/tests -q
	cd web && npx vitest run

dry-run:            ## scan everything, write nothing, print results
	$(PY) -m job.run --dry-run

run:                ## one real scan from this machine
	$(PY) -m job.run --runner local

watch:              ## sold watch: look again at old comps and deals (daily on Actions)
	$(PY) -m job.watch

eval-pricing:       ## how close are the resale estimates to real sold prices? [LIVE=1 prices eval/golden.csv on eBay]
	$(PY) scripts/eval_pricing.py $(if $(LIVE),--live,)

migrate:            ## apply supabase/migrations + seed to the hosted project
	$(PY) scripts/migrate.py

auth:               ## (re)configure Supabase auth + owner account
	$(PY) scripts/configure_auth.py

deploy:             ## build + deploy the PWA to Vercel
	$(PY) scripts/deploy_web.py

secrets:            ## copy .env secrets into GitHub Actions
	$(PY) scripts/set_gh_secrets.py

add-user:           ## make add-user EMAIL=friend@example.com [TRANSFER_FROM=you@example.com]
	$(PY) scripts/add_user.py $(EMAIL) $(if $(TRANSFER_FROM),--transfer-from $(TRANSFER_FROM),)

reset-password:     ## make reset-password EMAIL=friend@example.com
	$(PY) scripts/add_user.py --reset-password $(EMAIL)

screenshots:        ## iPhone screenshots of every screen into web/screenshots (needs `npm run dev` running)
	cd web && node scripts/screenshots.mjs $(URL)

launchd-install:    ## fallback: run the scan hourly from this Mac
	./launchd/install.sh

launchd-uninstall:
	./launchd/install.sh --uninstall
