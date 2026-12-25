# Changelog

One version per merged pull request, tagged `vX.Y.Z` on its merge commit.
`[feat]` raises the minor version (0.5.0 → 0.6.0); `[fix]`, `[docs]`, `[chore]` and
other types raise the patch version (0.5.0 → 0.5.1).

## v0.46.1 — #89 [fix][stapply] Real country for BambooHR jobs listed only as "Remote"
- Stapply's dataset turns a BambooHR place like "Pakistan (Remote)" into a bare "Remote", which the
  place rules read as unrestricted, so a remote job for another country could be emailed. For fitting
  BambooHR jobs with a bare "Remote" (max 10 a run, 2-4 s apart, stops at the first error) yojobs now
  reads the country from BambooHR's public job page (`/careers/<id>/detail`).

## v0.46.0 — #87 [feat][applications] Archive applications after 45 days without news
- An open application (applied or interview, not an offer) with no news for `archive_applications_days`
  (settings.yaml, default 45, 0 = off) becomes "no answer", with an "archived: no news for 45 days" stage.
  Each run does it and logs it; the weekly email lists the week's archived applications.
- "Follow up?" and the days without news now also count a new stage as news, not only a status change.
## v0.45.2 — #88 [fix][dedupe] Same company under a shorter name or another site's name
- "Acme" and "Acme Software" (a name that is the first words of the other) count as one company when
  checking for jobs emailed before, and when listing weekly near misses: the same job from two sites
  no longer shows twice, and a near miss already emailed under the longer name is left out.
- A job emailed from an Ashby, Greenhouse or Lever link also counts under that board's company,
  so an aggregator's wrong company name doesn't let a copy through.
- Marking near misses as listed also covers the unlisted copies under the other name.

## v0.45.1 — #86 [fix][email] Seen before: only reposts, changed ads or changed titles

- A job you applied to no longer goes to "Jobs you've seen before" just for that: new matches you
  applied to are ordinary matches with their "⚠ you applied" note, and "still advertised after your
  rejection" reminders are gone (the `reminders` table is no longer used).
- New: an emailed job that comes back under another title ("Director of …" now "… Lead") is sent once
  more, `title changed since it was emailed 4 Feb (was "…")` (`Store.retitled`); case, punctuation and
  "(m/f/d)" don't count. Your application is found under the earlier title too.
- Heading: "Jobs you've seen before (reposted or changed)".

## v0.45.0 — #85 [feat][email] Re-send changed ads and jobs still listed after a rejection

- An emailed job (same link) whose ad text has changed a lot since (less than 70% the same) is emailed
  once more in the "Jobs you've seen before" section: "ad changed since it was emailed 4 Feb".
  Emailed jobs saved without ad text get it quietly on the next run (`Store.changed_ad`).
- A fitting job from an application you were rejected from or withdrew from that is still listed 14+ days
  later is emailed once, even if the ad is older than the run's window: "still advertised 30 days after
  your rejection (2 Mar)". New `reminders` table, so each application is reminded only once.
- Before, dedupe hid both: the link or title had been sent already, or the ad was too old for the window.

## v0.44.2 — #84 [chore][tests] More made-up company names in tests, docs and examples

- Tests, fixtures, comments, the README sample output and the changelog use made-up company names
  instead of real ones; three boards left the example `companies.yaml`. No behaviour change.

## v0.44.1 — #83 [chore][docs] Made-up examples in tests, README and changelog
- Examples in tests, the README and older changelog entries use made-up companies (Acme, Globex,
  Initech…) instead of real application records and scores. No behaviour change.

## v0.44.0 — #82 [feat][email] Section for jobs you've seen before (reposts, changes)
- A new match whose ad text mostly matches an earlier ad of the same company under another title
  (emailed or near miss, any age; same 8-word-run test as copied ads) is a repost or a changed
  ad: it is still emailed, but in its own last section, "Jobs you've seen before (reposted,
  changed or applied)", with `was "<old title>" · <emailed|near miss> <date>`. Jobs you applied
  to go there too. The subject counts them ("2 new jobs + 1 seen before").
- A repost of a job you applied to gets "⚠ you applied …" through its earlier version, even when
  the title changed too much to match the application.
- Applied twice to the same job: the latest application is shown.
- Case: a renamed ad ("(Senior) Engineering Manager, Infrastructure" → "Engineering Manager,
  Infrastructure & Operations") was emailed as a brand-new job.

## v0.43.1 — #81 [fix][sources] Real employer name from the job's own board link
- An aggregator job whose link is an Ashby, Greenhouse or Lever board gets the board's name when
  the company it was listed under has nothing in common with it; the email notes "listed as
  <old name> on <source>", and the Kununu / Glassdoor links search the real employer.
- Case: StartupMap filed a job from `jobs.ashbyhq.com/dataforge/...` under another company.
- Personio / Recruitee links are left alone (their addresses often carry a legal entity's name).

## v0.43.0 — #80 [feat][linkedin] Ad text from freehire when LinkedIn refuses; retry
- When LinkedIn refuses a job page (429), the ad text comes from freehire's copy of the same
  posting (`/jobs/find?url=` + `/jobs/<slug>`, no LinkedIn request; up to 10 per run,
  `freehire_fallback: false` to turn off). The job then gets the normal rules.
- A near miss kept only for "ad text not available" is opened again when a later run finds
  it (14 days); with its text it becomes a match, or a near miss with its real reason.
- Case: a "Lead DevOps Engineer" ad (Kubernetes in the ad) sat as a near miss after
  LinkedIn's 429 and was never reopened.

## v0.42.0 — #79 [feat][applications] HTML page of your applications
- `--applications --html` writes `config/applications.html` and opens it (click a header to sort): every application,
  oldest first, with all stages, notes, days without an answer and its status, untruncated.
- Status colours: interview green, applied blue, rejected red.
- Application tracking is fully optional: the example moved to `config.example/optional/`, so
  `cp -R config.example config` no longer turns it on; without `config/applications.yaml`,
  `--applications` says tracking is off and `--html` writes nothing.
- "Found by" shows whether yojobs emailed you the job, or listed it as a weekly near miss, before
  you applied (same link, or same company with a similar title); optional
  `found_by: yojobs | outside` overrides it.

## v0.41.0 — #78 [feat][applications] Stages per application and a summary report
- `applications.yaml` entries get `stages` ("<date> <what>", oldest first; `--applied` and
  `--set-status` add one).
- `--applications` prints a summary ("Since 2 Nov: 23 applications — 2 interview, 14 rejected…",
  "Reached an interview or more: 4 of 23 (17%)") and a table with each application's last stage.
- The weekly email shows the same counts above the open applications.

## v0.40.0 — #77 [feat][applications] Track your applications in config/applications.yaml
- New `config/applications.yaml` (personal) and `applications.py`: company, title, link, applied,
  status (applied | interview | offer | rejected | withdrawn | no answer), updated, notes.
- `--applied <link>` (title + company from yojobs' records, or `--company` / `--title`),
  `--set-status <link|company> <status>`, `--applications`.
- A new match you applied to gets "⚠ you applied 2 Dec (rejected)"; the weekly email lists open
  applications, with "follow up?" after 10 days without news. Idea from career-ops' tracker.

## v0.39.0 — #76 [feat][weekly] Leave closed ads out of the weekly near misses
- Near misses can be days or weeks old. New `liveness.py` asks the hiring system's public API
  whether the ad is still listed: Greenhouse / Lever (404 = gone), Ashby / Personio (board no
  longer lists it; one request per board). Anything unclear or another site keeps the job.
- The weekly email leaves closed ones out ("N more already closed, not listed") and marks them
  done. First trial: 6 of 9 checkable near misses from 17 Nov were already closed.
- Idea from career-ops' liveness check.

## v0.38.0 — #75 [feat][weekly] List company boards with no jobs for 30+ days
- Failing boards were already listed; a board that answers but stays empty (the company moved
  to another system and left the old board up) did nothing, silently.
- The companies source records since when each board has had no jobs (`empty_boards` in the
  meta table; cleared when jobs come back or the board leaves the config). The weekly email
  lists boards empty for 30+ days. Idea from career-ops' empty-boards check.

## v0.37.0 — #74 [feat][dedupe] Don't email another company's copy of an ad
- "ScoutFox24 Vergleichsportale UG" listed Scout24's "Lead Platform Engineer" on StepStone with
  Scout24's own text; yojobs emailed it as a new job (company names differ).
- A match is now a `copy` (logged, not emailed) when an emailed job or an earlier match in the run
  has the same title under another company and the ad names that company at least twice (and more
  often than its own poster), or a similar title and ≥ 50% of the same 8-word runs of text.
- `seen` gets an `ad` column (first 6000 characters of each emailed job's text).
- Idea from career-ops' repost detection.

## v0.36.0 — #73 [feat][email] Note IC and manager-of-managers roles from the ad text
- Titles hide the level ("Lead Platform Engineer" is an IC role at Scout24; "Tech Operations Lead"
  leads team leads at Riverty). New `rolelevel.py` reads explicit wording in the ad and adds
  `⚠ IC role (no reports)` or `⚠ manages managers` to the job in the email.
- Tested on about 20 real ads: one IC role, five manager-of-managers roles and the rest with
  no note, as expected. Idea from career-ops' archetypes.

## v0.35.3 — #72 [fix][filter] Catch "remote-first within" and "entitled to work in" limits
- Carbon60's "Reliability Architect/Pod Lead" (stapply bamboohr, location just "Remote") was emailed,
  but its ad says "remote-first within Canada" and "legally entitled to work in Canada".
- The residence check now also reads "remote-first in/within …" and "(legally) entitled / eligible /
  authorised / permitted to (live and) work in …". An allowed place in any limit still keeps the job
  ("eligible to work in the EU").

## v0.35.2 — #71 [fix][log] Say what happened to each CV-scored near miss
- The log showed "CV match 1/2: …: 4%" for near misses without saying they were near misses
  or why they weren't emailed. Now a header line ("CV match of 2 new near misses (emailed only
  from 75%)") and one outcome line per job, e.g. "near miss Acme Bank — Lead .Net Engineer
  (no Kubernetes in the ad): CV match 4% < 75% → not emailed, kept for the weekly summary".

## v0.35.1 — #70 [fix][filter] Accept a city named in the ad's Location: line
- ORBITEX's "Engineering Manager - Platform Engineering" was dropped: Ashby lists it only in
  Tampere (hybrid), while the ad says "Location: Tampere, Finland / Berlin, Germany".
- On-site / hybrid jobs now also pass when a short `Location:` / `Office:` / `Standort:` line
  in the ad names one of your `onsite_cities`. Cities mentioned in prose don't count.

## v0.35.0 — #69 [feat][email] Kununu and Glassdoor review links for each job
- Each job in the email gets a `Reviews: Kununu · Glassdoor` line with search links for the
  company (legal forms such as GmbH, Inc. or SAS are left out of the search).
- Links only: both sites block scripts (Kununu answers with an empty bot challenge, Glassdoor
  with a Cloudflare captcha) and have no public API, so yojobs doesn't fetch ratings.

## v0.34.1 — #68 [fix][matching] Same ad, same CV score: unload the model after each answer
- The same ad got very different CV matches (Finom: 25%, 65%, then 8%). Cause: with the
  model kept loaded, Ollama resumes a new prompt from a cache checkpoint of the previous one
  and computes the rest in chunks; gpt-oss (sliding-window attention) then rates borderline
  criteria differently. Computed from scratch, the same ad always gets the same answer.
- New `keep_alive` setting in `matching.yaml`, default `0`: Ollama unloads the model after
  each answer, so every ad is computed whole. About 40 s per job instead of 20; `"5m"` keeps
  the old, faster behaviour.
- Trial: four ads scored in one process with other ads in between: each got the same score
  every time (before: one ad went from 8% to 65% after other ads).

## v0.34.0 — #67 [feat][companies] Read Greenhouse boards on its EU servers
- Boards at `job-boards.eu.greenhouse.io/<id>` (e.g. TradeNest, Finom) can now be followed:
  `greenhouse: [eu:<id>]` in `companies.yaml`, like Lever's EU boards. Their job API is
  `boards.eu.greenhouse.io` (same format as the US one).
- Ad text for EU Greenhouse links (title-only sources, `--match`) now comes from the EU API;
  before, the US API was asked and the text was missing.
- The weekly board discovery also checks Greenhouse's EU servers.

## v0.33.4 — #66 [fix][filter] Remote offer: only nearby "days" make it partial
- #65's check for an ad offering remote work skipped any "sentence" that also said "days",
  to leave out "2 days remote a week". But benefits lists lose their bullets and become one
  long sentence, so "20 paid vacation days ... Opportunity to work remotely" (TradeNest,
  location "Europe") was not counted as remote and the job was dropped.
- Now only words within ~50 characters of the remote phrase can make it occasional or
  partial ("work remotely up to 3 days per week" still doesn't count).
- Replayed over 44 stored ads: one more counts as remote, correctly (Orcrist: "Remote-first,
  Germany-wide").

## v0.33.3 — #65 [fix][filter] Count unlabelled country-wide jobs as remote when the ad says so
- A job whose board gives no work mode and only a country or region as location
  ("Germany") was treated as an office job outside Berlin and dropped, even when the ad
  offers remote work (Finom: "working remotely or in a hybrid model across Europe").
  Such jobs now count as remote when the ad offers it ("fully remote", "remote-first",
  "working remotely", "work from anywhere", "100% remote"); occasional or partial remote
  days ("2 days a week", "occasionally") don't count. The remote checks then apply as
  usual (office days, "remote in the UK only").
- A city in the location ("Hamburg, Germany") keeps the job an office job, and a board's
  own work mode always wins.
- "remotely or hybrid" no longer counts as an office requirement.
- Replayed over 44 stored ads: one changes (GAMBIT, "Germany", "up to 100% remote").

## v0.33.2 — #64 [fix][matching] Never read personal_info.md as the CV; add cv_file
- With no `cv.*` file, the CV match used the newest file in `cv/`, so a newly added
  `cv/personal_info.md` (application details) replaced the CV and every score dropped
  (an SRE Team Lead ad: 13%). `personal_info.md` is now skipped like `wishes.md`.
- New optional `cv_file:` in `matching.yaml` names the CV exactly; if that file is
  missing there is no CV (`--cv-check` says so) rather than another file.
- Cached scores need no clearing: they are keyed on the CV text, so the wrong ones are
  never reused.

## v0.33.1 — #63 [fix][filter] Drop remote jobs whose ad limits them to other countries
- A remote job labelled broadly ("Remote, Europe") whose ad says where the candidate must
  be ("remote in the UK", "must be located in the US", "UK only", "UK-based role") is now
  dropped unless one of those places is in `remote_regions` or `onsite_cities`. A stated
  preference ("our preference is for this role to be based in the UK") counts as a limit.
- Only phrases about the candidate or role count: "headquartered in London" or "offices
  across Europe and the US" don't.
- Found by Synthesia's "Director of Cloud Infrastructure" (freehire: remote, Europe; ad:
  UK). Replayed over 204 stored ads: 11 dropped, all limited to the UK, Ireland,
  Portugal, Austria or Stockholm/London.

## v0.33.0 — #62 [feat][sources] Add freehire (free job search API, incl. Workday boards)
- New source `freehire`: [freehire.me](https://freehire.me)'s free JSON API (personal use,
  no key) over ~4.9M tech jobs read from hiring systems, including Workday,
  SmartRecruiters and SuccessFactors boards yojobs can't read directly.
- 4 requests per run: 2 title searches (the profile's area words) × Germany / remote
  EU-worldwide, jobs freehire first saw since the last run, full ad text. Reposts from
  other job sites are left out. Each search shows in the weekly Searches table.
- A job's date is when freehire first saw it, so jobs it only just found still count as new.
- Trial: found Pencil's "Lead Engineer - AI Platform - EMEA - Remote" (posted before we
  followed Pencil's board, so `companies` never saw it as new).

## v0.32.2 — #61 [docs][readme] Step-by-step "How to install" section
- New "How to install" section: what you need (Mac, Homebrew, Python, Gmail with 2-step
  verification; optional RAM/disk for the CV match) and eight numbered steps, from
  installing Python to automatic runs. Homebrew itself is linked, not explained.
- The Gmail App Password steps moved into it; the CV match section now says how to
  install and start Ollama.

## v0.32.1 — #60 [fix][logs] Line up the run summary in columns
- The per-source table after each run is sized to the longest source name, so long names
  (welcometothejungle, remoterocketship, berlinstartupjobs) no longer push their line out.
- Fetched, recent and matched counts and the time are right-aligned numbers.
- In the "matches:" list the "→ already sent ..." notes start in the same column.

## v0.32.0 — #59 [feat][blocklist] Company lists that warn about or block companies
- `company_lists:` in `blocklist.yaml` names files of companies (one per line, other names
  after `|`, `#` comments), each with an action: `warn` emails the jobs with a
  "⚠ <label>" note (alerts and weekly near misses), `block` adds the names to
  `blocked_companies`.
- Whole names only, compared like the blocklist (case, punctuation, legal suffixes
  ignored). A missing file or unknown action stops with a config message.

## v0.31.0 — #58 [feat][matching] Email near misses with a high CV match right away
- A near miss (passed every rule except the required words, e.g. no "Kubernetes" in the
  ad) whose CV match is at least `near_miss_min_score` (75) goes out with the next alert,
  marked "near miss: no Kubernetes in the ad", instead of waiting for the weekly email.
  Example: Capco's Infrastructure Manager (83%) only showed up in a weekly email.
- Up to `near_misses_per_run` (5) new near misses are CV-scored per run (cached, local
  Ollama, no site requests). `near_miss_min_score: 0` keeps the old behaviour.

## v0.30.4 — #57 [fix][filter] Trust a "Remote <place>" location over a hybrid tag
- A job tagged hybrid whose location says remote ("Remote Germany") now counts as remote,
  so the normal region rule decides it. Ticketeer's Platform Team Lead on Lever was dropped
  because "Remote Germany" isn't Berlin.
- Locations that also say hybrid or on-site, and ads that ask for office days, are
  handled as before: the office must be in `onsite_cities`.

## v0.30.3 — #56 [fix][schedule] Keep the Mac awake while a scheduled run is going
- A scheduled run starts `caffeinate -i -w <its process>`: the Mac doesn't idle-sleep until
  the run (and a weekly email it sends) is done, so a run started just before you walk
  away finishes instead of stalling in sleep. Closing the lid on battery still sleeps.
- Without caffeinate (not macOS) the run goes ahead and says so in the log.

## v0.30.2 — #55 [fix][schedule] Don't start a scheduled run in a Power Nap wake
- macOS wakes a sleeping Mac for a few seconds now and then (Power Nap / maintenance),
  and launchd fires then: on 24 Nov a run started at 20:19 that way crawled along in those
  slices until 09:18 the next day, and 6 company boards timed out. A due run now waits
  when `pmset -g systemstate` shows no graphics (a "dark wake"); the next real wake starts
  it. If pmset can't be read, runs go ahead as before.

## v0.30.1 — #54 [fix][weworkremotely] Use the ad's remote location, not "Anywhere in the World"
- We Work Remotely tags many jobs "Anywhere in the World" that are remote in one country
  only (Reddit "Remote - United States", Pinterest "Remote, CA, US", Grafana "Republic of
  Ireland (Remote)"). The ad's "Headquarters:" line is now the location when it mentions
  remote work and names a place; a plain head office ("San Francisco, CA") or a bare
  "Remote" keeps the feed's region. In today's feed: 69 of 100 locations more precise,
  4 US/Ireland/Canada-only jobs no longer pass.

## v0.30.0 — #53 [feat][companies] Read company boards on Deel's hiring system (jobs.deel.com)
- New hiring system `deel` in `companies.yaml` (`deel: [<id>]` for `jobs.deel.com/<id>`): one
  page per company holds every job with its ad text, places and work mode (robots.txt allows
  these pages; its `/api/` is off-limits and not used).
- Deel's own page (`deel: [deel]`) lists jobs fed from Ashby with countries but no ad text or
  work mode: the job pages of up to 5 unknown jobs per run whose title would fit (as remote)
  are opened, with 2–4 s pauses; a 403/429 stops them for that run.

## v0.29.2 — #52 [fix][stapply] Keep jobs that say "Remote" only in the location
- The Stapply query also keeps jobs whose location text says "Remote" but whose remote flag
  isn't set (Workday: ~680 such jobs this month were skipped).

## v0.29.1 — #51 [fix][weekly] Re-check stored near misses against today's rules
- The weekly email re-checks stored near misses against today's title rules before CV
  scoring and listing them: jobs a newer exclusion rejects (e.g. SAP, Account Manager,
  saved before those rules) no longer use scoring slots or appear in the email.
- Same company + near-identical title counts as one near miss (as for alerts).
- The same job from another portal (same key) is marked done with the listed one, so it
  no longer comes back the following week.

## v0.29.0 — #50 [feat][sources] Optional Stapply job dataset source (off by default)
- New source `stapply`: Stapply's open daily job dataset, read with DuckDB (optional
  dependency) from Parquet over HTTP; each slice's daily snapshot read once, jobs in Germany
  or remote since the last read, ad text only for fitting titles; multi-city ads keep all
  offices. Off in the example config (`runs_per_day: 1`).
- The weekly Searches table lists each Stapply slice, to judge whether it's worth keeping.

## v0.28.0 — #49 [feat][linkedin] Fewer LinkedIn searches per run, each with its own lookback
- `searches_per_run: N` (LinkedIn, `sources.yaml`): each run does only the next N searches
  in the saved rotation, so the searches are spread over several days.
- Each search looks back to when it last ran completely (+2 h margin, at most 7 days)
  instead of to LinkedIn's last full run; a search interrupted by a 429 isn't marked done.
- The run keeps jobs from that longer lookback (a source can widen the run's date window).
- The log shows each search's lookback (hours) and how many jobs it returned.

## v0.27.0 — #48 [feat][linkedin] A throttled run counts as the day's LinkedIn run
- `runs_per_day` now counts throttled runs too: after LinkedIn answers 429, it isn't asked
  again the same day (before, every later run tried again and was blocked at once).
- The next day's run still starts with the interrupted search and looks back to the last
  full run, so nothing in between is skipped.

## v0.26.2 — #47 [fix][search] Keep the order of search terms from the profile
- Sources with their own search (Himalayas) searched the `ad_must_mention` words in
  alphabetical order (AKS, EKS, GKE, K8s, Kubernetes, OpenShift). They now run in the order
  written in `profile.yaml`, so the preferred terms come first and still run if the site
  starts throttling later in the run.

## v0.26.1 — #46 [fix][discovery] Ignore unused Pinpoint accounts with sample jobs
- Unused Pinpoint accounts answer with the same sample jobs ("Head of DEI – Belfast",
  "Head of DEI – US", "Marketing Manager", …); `beam` and `hellobetter` looked like those
  companies' boards. Board discovery no longer suggests a Pinpoint board whose jobs are
  only these samples.

## v0.26.0 — #45 [feat][companies] Read Pinpoint job boards
- New hiring system for `companies.yaml`: `pinpoint: [<id> or career domain]`, read from
  Pinpoint's public `postings.json` (title, location, work mode, full ad text). E.g.
  adm-Indicia's "Infrastructure Lead – Europe" (fully remote) on careers.admgroup.com.
- The feed has no posting date or company name: new jobs are told apart by the seen list,
  and the company name comes from the domain ("Admgroup").
- Board discovery also tries `<id>.pinpointhq.com`.

## v0.25.1 — #44 [docs][config] Explain that short title words cover longer ones
- `config.example/profile.yaml`: words match anywhere in the title, so "Manager" already
  covers "Engineering Manager" and "Lead" covers "Team Lead" / "Tech Lead"; listing both
  finds no extra jobs. Whole words only ("Lead" ≠ "Leader", "Leiter" ≠ "Teamleiter"), and
  searches.yaml terms are different (each is its own search).
- The example's role list drops "Engineering Manager" (covered by "Manager").

## v0.25.0 — #43 [feat][enrich] Open the ad for jobs from title-only sources
- Welcome to the Jungle, StartupMap and 4dayweek list jobs without the ad text, and 4dayweek
  without a location: its empty location counted as "remote, no restriction", so Sainsbury's
  "Engineering Manager – PaaS Cloud" (hybrid, London) was emailed. For jobs whose title fits
  (and that aren't known yet), yojobs now opens the ad once (`yojobs/enrich.py`) and fills
  in what's missing: Greenhouse / Lever / Ashby links through their APIs, 4dayweek pages
  from their embedded job data (location, work mode, text), other pages from their
  schema.org JobPosting (Welcome to the Jungle, company sites).
- So the Kubernetes check, the work-mode hint and the CV match see the real ad. A source's
  own location / work mode is kept; only empty fields are filled.
- At most 10 ads per run, 2–4 s apart; a site answering 403/429 isn't asked again that run;
  a failed lookup leaves the job as before ("not verified").
## v0.24.1 — #42 [fix][dedupe] Ignore "in <place>" at the end of job titles
- Datalyst's "Team Lead - Site Reliability Engineering (m/f/d) in Berlin or Freiburg" (LinkedIn,
  17 Nov) came again from Welcome to the Jungle as "Team Lead Site Reliability Engineering":
  the trailing "in Berlin or Freiburg" made the titles too different (5 of 9 words). A
  trailing "in …" clause is now dropped when the word after "in" is a place (Berlin, Germany,
  Remote, …); "Engineer in Cloud Security" stays as it is.

## v0.24.0 — #41 [feat][linkedin] Continue searches where the last run stopped
- LinkedIn's search order used to rotate with the clock (one step every 4 hours), so after a
  429 the next run didn't really start with the skipped searches. Now the next start is saved
  (meta table `linkedin_next_search`): after a 429 the next run starts with the search LinkedIn
  interrupted (it may be incomplete), so every search is reached even if each run only gets
  through a few. After a complete run the start moves on by one.
- If the saved search is no longer in `searches.yaml`, the configured order is used.

## v0.23.1 — #40 [fix][filter] Treat "remote" ads that require office days as hybrid
- Yubo's "SRE Platform Manager" (Paris) arrived as remote: LinkedIn and euremotejobs label it
  remote, but the ad says "our hybrid model calls for only two office days a month" in the
  Paris office. A remote-labelled job whose ad asks for regular office presence (weekly or
  monthly office days, or a stated hybrid policy) now counts as hybrid, so its office must be
  in one of `onsite_cities` (Berlin). Sentences that make the office optional or are about
  offsites/retreats don't count.
- The email's work-mode hint understands monthly office days ("hybrid · 2 office days/month").

## v0.23.0 — #38 [feat][logs] Delete log lines older than N days (logs: keep_days)
- New `logs:` in `config/settings.yaml`: `keep_days` deletes lines older than that many days,
  `max_mb` caps each file's size (newest half kept), `files` defaults to yojobs' and
  Ollama's logs. Without settings, the old behaviour stays (yojobs.log capped at 2 MB);
  ollama.log now gets the same 2 MB cap.
- Scheduled runs write the date on every log line (`2026-11-19 07:07:18`), so lines can be
  dated; Ollama's own timestamps are understood too.
- Files are rewritten in place: launchd and `ollama serve` keep appending to them.

## v0.22.1 — #37 [fix][discovery] Survive huge or odd job-board answers
- Board discovery crashed on a company with a very large Ashby board: the answer is cut off
  at 3 MB and isn't valid JSON. A cut-off answer that starts with a job list now counts as a
  board (Ashby, Lever, Recruitee — the name is read from the first offer), and an error from
  one system no longer stops the others.
- The weekly summary is sent even if board discovery fails (noted in the log).

## v0.22.0 — #36 [feat][companies] Read company boards on Lever's EU servers
- Companies hosted on Lever's EU servers (jobs.eu.lever.co/<id>, e.g. Quantinuum) weren't
  found: yojobs only asked api.lever.co. Write them as `lever: [eu:<id>]` in
  config/companies.yaml; they're read from api.eu.lever.co.
- The weekly board discovery also tries Lever EU and suggests `lever: eu:<id>`.

## v0.21.1 — #35 [fix][linkedin] Spread LinkedIn requests out to avoid throttling
- LinkedIn answered 'too many requests' (429) on 18 and 19 Nov after 1 and 14 searches:
  the 20 searches went out in ~4 minutes (4–8 s apart, 2–5 s between job pages).
  Now 20–40 s between searches and 8–15 s between job pages, configurable per site
  as `search_pause` / `page_pause` in `config/sources.yaml`. LinkedIn takes ~15–20 min
  in a scheduled run.

## v0.21.0 — #34 [feat][log] List each match's outcome and a summary after a run
- "emailed 0 new of 2 matches" didn't say why. After an `--email` run the log now lists
  every match as `new` (emailed now), `sent` (already sent on <date>, and as which title or
  from which source if different) or `duplicate` (same job as an earlier match in this run),
  then a summary: "2 matches: 0 new, 1 already sent before, 1 duplicate in this run".
  Preview runs print the summary line too.
- README: dedupe note updated for the bracket rule of v0.20.1.

## v0.20.1 — #33 [fix][dedupe] Read bracketed title parts when only one title has them
- "Head of Platform (Infrastructure & DevOps)" (StartupMap) and "Head of Platform –
  Infrastructure, DevOps" (Remote Rocketship) weren't recognised as the same Mimica job:
  the bracketed part was always ignored. Titles are now compared with and without the
  brackets when only one has them (closer result counts), and with them when both do,
  so "EM (Platform)" vs "EM (Data)" are no longer merged either.

## v0.20.0 — #32 [feat][sources] Add Remote Rocketship from its job sitemaps
- New source `remoterocketship`: its English job sitemaps (worldwide + rest of world,
  3 requests, ~50,000 URLs); keeps jobs updated within the window whose URL says they're
  open to Germany, Berlin, Europe, EMEA or worldwide; titles filtered before anything else;
  job pages (schema.org JobPosting: full ad, exact countries, date, company) only for new
  candidates. The German section (machine-translated titles/pages) isn't used.
- First preview (30 days): 5,362 jobs in scope, 10 candidates, 3 matches (nTopology
  EM Distributed Computing Platform, Chainworks DevOps Manager, Mimica Head of Platform).

## v0.19.0 — #31 [feat][sources] Add the Remote.com job board
- New source `remotecom`: one search page per term of the `only: [remotecom]` group in
  searches.yaml (`/jobs/all?query=…`, allowed by robots.txt); job data from the page:
  title, company, where they hire (worldwide or regions/countries), work mode, date,
  salary. Job pages (schema.org JobPosting, full ad) only for jobs that pass the title
  and place rules and aren't known yet. Counts in the weekly "Searches" table.
- The example's main search group is now limited to LinkedIn, Indeed and StepStone.

## v0.18.0 — #30 [feat][weekly] Suggest job boards of companies that hire for your profile
- Weekly: companies from the last 30 days' matches and near misses that aren't in
  companies.yaml are checked once (up to `weekly.discover_boards`, default 15 per week)
  for a public board on Greenhouse, Ashby, Lever, Personio, Recruitee or Teamtailor,
  trying a few spellings of the name. A board counts only if its reported name matches
  (whole words, same first word), or, where the system reports none, the id is the full
  name. Suggestions show the line for companies.yaml until it's added.

## v0.17.0 — #29 [feat][companies] Add Teamtailor career sites as a hiring system
- `teamtailor:` in companies.yaml: a company's Teamtailor career site feed
  (`https://<id>.teamtailor.com/jobs.rss`, or the company's own career domain), which
  robots.txt allows. Title, full ad text, date, locations (city, country), department,
  and the work mode from `remoteStatus` (fully/remote, hybrid, none).

## v0.16.0 — #28 [feat][weekly] Show matches and near misses per search in the weekly email
- LinkedIn, Indeed and StepStone jobs remember which search found them ("SRE Manager ·
  Berlin"); stored with emailed jobs and near misses (new `found_by` columns, added
  automatically to existing databases).
- The weekly email (and `--weekly`) has a "Searches" table: matches emailed / near
  misses per configured search over the last 7 days, including searches that found
  nothing, to decide which searches to drop.

## v0.15.1 — #27 [perf][linkedin] Fewer LinkedIn requests: skip known jobs, shorter lookback
- Job pages are only opened for candidates not already emailed or already near misses
  (the same jobs used to be reopened every run).
- LinkedIn looks back only since its last full (unthrottled) run plus 2 hours, when
  that's shorter than the general window: with one run a day ~27 h instead of 73 h,
  so fewer result pages. After missed days it looks back further, up to the window.

## v0.15.0 — #26 [feat][sources] Limit a source to N runs a day (LinkedIn once a day)
- New per-source setting `runs_per_day`: after that many runs today the source is
  skipped (shown as "skip", not as a problem). A run in which the source was throttled
  doesn't count, so a later run retries. `--source <name>` always runs it.
- The example config sets `linkedin: runs_per_day: 1`: LinkedIn throttled 28 searches x
  3 runs a day (429 from the first search all afternoon on 2026-11-18).

## v0.14.1 — #25 [chore][scripts] Add status.sh to see whether a run is in progress
- `./scripts/status.sh`: whether a run is in progress (automatic or manual, how long,
  latest log lines), today's automatic runs, when the next is due, and the launchd
  agent's state and interval.

## v0.14.0 — #24 [feat][weekly] CV-score the weekly near misses and list the best first
- Near misses now keep their ad text (new `description` column; added automatically
  to existing databases; older near misses stay unscored).
- With CV matching on, the weekly email scores up to `weekly.near_misses_scored` (15)
  pending near misses with your CV and criteria, lists them best first and shows the
  "CV match NN% · role: …" line. Scores are cached, so previews don't redo them.

## v0.13.6 — #23 [chore][ci] Run the tests on GitHub for every pull request
- GitHub Actions workflow (`.github/workflows/tests.yml`): installs the requirements on
  Ubuntu with Python 3.12 and runs the unit tests on every pull request and push to
  main; the result shows as a ✅/❌ check on the pull request.

## v0.13.5 — #22 [fix][schedule] Check every 10 minutes so runs start soon after the Mac wakes
- launchd's interval timer doesn't fire while the Mac sleeps, so with 30-minute checks
  a due run could wait up to 30 minutes after waking (13:15 check slept through,
  run only at 13:28 by hand). The agent now checks every 10 minutes; reinstall it with
  `./scripts/install-launchd.sh` to apply.
- "Scheduled run not due" is logged at most once an hour, so the log doesn't grow.

## v0.13.4 — #21 [fix][cli] Let --cv-check continue with the run it's combined with
- `--cv-check` on its own still only shows the CV match setup. Combined with run
  options (`--days`, `--email`, `--source`, `--match`, `-v`…) it now shows the setup
  and then runs; before, `--cv-check --days 90 -v --email` silently did nothing else.

## v0.13.3 — #20 [fix][dedupe] Treat the same job retitled on another portal as a duplicate
- Duplicates were only caught by an identical normalized company + title, so the same
  job was emailed twice when portals titled it differently (Learnbox on Himalayas and
  Arbeitnow; Voltra on Welcome to the Jungle and StartupMap).
- Now also: same company and titles sharing more than 65% of their words (brackets such
  as "(GCP/Kubernetes)" ignored), within dedupe_days, across runs and within a run.
  "Engineering Manager Banking Platform" vs "… AI Platform" stay two jobs.

## v0.13.2 — #19 [fix][linkedin] Use the job page's location and the ad's remote region
- Some LinkedIn search cards have no location; for a remote job an empty location
  counted as "no restriction", so remote jobs in Cracow, Portugal and Barcelona were
  emailed. The location now comes from the job page (fetched anyway for the
  description) when the card has none.
- The remote region named in the ad ("fully remote and global", "remote within the EU")
  is added to the location for the remote_regions rule, with the note "remote region
  from the ad, check": global/EU remote roles pass, "remote, based in Barcelona" doesn't.

## v0.13.1 — #18 [fix][linkedin] Stop on throttling instead of waiting minutes per search
- jobdrop retried LinkedIn's 429 ("too many requests") 3 times honouring Retry-After:
  four searches in one run stalled ~15.5 minutes each (LinkedIn took 78 min).
- LinkedIn requests now never retry 429s or wait for Retry-After (5xx: 2 short retries).
- A 429 stops the run's remaining LinkedIn searches/descriptions, reported to the
  health checks ("throttled"); the search order rotates each run, so the next run
  starts with the skipped ones.

## v0.13.0 — #17 [feat][matching] Add --criteria for one run; allow all five criteria
- `--criteria role,skills,gaps,wishes` overrides `criteria:` from matching.yaml for one
  run (with `--match` or a normal run).
- Up to 5 criteria (was 4), so all of role, skills, seniority, gaps, wishes can be
  rated together (role already covers skills + seniority, so they then count twice).

## v0.12.0 — #16 [feat][matching] Score from rated criteria instead of a free 0-100 number
- The model rates 1 to 4 criteria (`criteria:` in matching.yaml; default
  `[role, skills]`) on fixed scales, and yojobs computes the score: fit criteria
  averaged, `wishes` multiplies. Available: role, skills, seniority, gaps, wishes.
- The same job scored 55, 80, 90, 92 and 78 with the old free number; with ratings,
  four jobs gave identical results in 3 runs each, and two bad fits scored 4%.
- Prompt: check the CV for other wordings before calling something missing (e.g.
  FinOps); what the wishes ask for (remote, async) counts in favour, and only a clear
  contradiction is a conflict.
- Email and `--match` show the ratings, e.g. "CV match 83% · role: good · skills: strong".
  Cached scores are recomputed (prompt version 3).

## v0.11.0 — #15 [feat][matching] Score any job ad against your CV with --match
- `--match <link | file | ->` scores one ad with the local model and prints title,
  company, place, how much text was found, the score, strengths, gaps and summary.
  Nothing is saved or emailed; works even when automatic matching is off.
- Links: Greenhouse, Lever, Ashby, Personio and Recruitee through their official
  APIs; other pages through their embedded JobPosting data, else the visible text.
  Blocked pages (403/429, bot checks, timeouts) aren't worked around: yojobs says to
  save the page from the browser and use the file.
- Files: .txt, .md, .pdf, .docx, .html (a page saved from the browser); `-` reads
  pasted text, e.g. `pbpaste | python -m yojobs --match -`.

## v0.10.1 — #14 [fix][stepstone] Judge the ad language by the ad's own text, not the summary
- StepStone's excerpt is its own German summary, even for English ads, so with
  `skip_ad_languages: [de]` every StepStone job was dropped (0 of 187 matched; e.g.
  kleinanzeigen.de's "Engineering Manager SRE & DevOps" was lost).
- The ad text is now benefits section (the ad's own words, in its own language) +
  excerpt + skills: English ads are kept, German ones still skipped.

## v0.10.0 — #13 [feat][sources] Add StepStone (search pages, Berlin, excerpt only)
- New source `stepstone`: one search page per term in `searches.yaml`, in city places
  only (robots.txt disallows its API and "home office" section, so no remote
  searches); ~25 results per page from the JSON embedded in the page.
- Job pages aren't opened (they timed out when tried): `ad_must_mention` is checked
  on the ~500-character excerpt plus skills; misses go to the weekly near misses.
  Matches are marked "excerpt only".
- A failed search is skipped and reported to the health checks; all failing is an error.
- A trial over 12 terms in Berlin found 3 matches, 2 of them on no other source.

## v0.9.2 — #12 [fix][http] Cap each download at 2 minutes in total
- The 30 s timeout applied to each read, so a connection trickling data could hang a
  download much longer: one company board (Notion) stalled a run for ~10 minutes.
  Each download now also has a 120 s total limit; a board that hits it is skipped
  and reported like any failed board.

## v0.9.1 — #11 [fix][matching] Give Ollama enough context for a full CV
- Requests now set `num_ctx` (`context_tokens`, default 16384). Ollama's default room
  (~2048 tokens) silently cut a real CV + ad (~4,600 tokens), and the model returned
  an empty answer, so the job was emailed without a score.
- An empty model answer is now reported as such, with a hint, instead of a JSON error.

## v0.9.0 — #10 [feat][matching] Login question and Desktop icon to start/stop Ollama
- `scripts/install-ollama-prompt.sh`: after every login, asks "Start Ollama for the
  yojobs CV match?" (closes by itself after 2 minutes; skipped if Ollama is running).
  Remove with `scripts/uninstall-ollama-prompt.sh`.
- `scripts/make-ollama-app.sh`: creates an "Ollama" app on the Desktop that shows
  whether Ollama is running and starts or stops it with a double-click.
- `scripts/ollama-ctl.sh status|start|stop`, shared by both; logs to
  `~/Library/Logs/ollama.log`.

## v0.8.0 — #9 [feat][matching] Optional CV match score from a local Ollama model
- Off by default (`config/matching.yaml`). When enabled, each new job is compared with
  your CV (`cv/`, git-ignored) and optional `cv/wishes.md` by a local model through
  Ollama; nothing leaves the Mac.
- The email shows "CV match 82% · strengths · gaps" and a one-line summary, best
  matches first. Score only: no job is hidden.
- Each job is scored once (cached per CV, wishes and model). If Ollama isn't running
  or the CV is missing, the email just has no scores.
- `--cv-check` shows the setup (CV file, wishes, Ollama, model).

## v0.7.0 — #8 [feat][config] Split the config into a config/ folder of small files
- `config/`: settings, profile, blocklist, sources, searches and companies in separate
  files; the same key in two files is an error.
- Shorter formats: searches as terms × places (shared by LinkedIn and Indeed), company
  boards grouped by hiring system, sources as `on` / `off`, excluded titles in named groups.
- Plain-English profile keys (`title_must_have`, `ad_must_mention`, `exclude_titles`,
  `title_any`, `where:`); the old names still work.
- A single `config.yaml` still works when there's no `config/`; `--split-config`
  converts one and checks the result loads to the same configuration.
- `config.example/` replaces `config.example.yaml`.

## v0.6.0 — #7 [feat][version] Add version number, --version and changelog
- `yojobs --version` prints the version; the HTTP User-Agent includes it.
- This changelog, and version tags for every merged pull request.

## v0.5.0 — #6 [feat][sources] Add euroremotejobs.com and Jobspresso via job feeds
- New sources from WP Job Manager feeds: euroremotejobs.com (newest 100 per run) and
  Jobspresso (newest 10 per run; its robots.txt disallows feed URLs with `?`).
- "Country, Europe" locations lose the generic "Europe", so UK-only jobs don't pass.

## v0.4.1 — #5 [docs][readme] Remove the robots.txt statement

## v0.4.0 — #4 [feat][filter] Add blocked_companies to never email jobs from listed companies
- `blocked_companies:` list; case, spaces and legal suffixes are ignored.

## v0.3.0 — #3 [feat][health] Warn about failing company boards; list them weekly
- A company board failing 3 runs in a row triggers one warning email; failing boards
  are listed in the weekly summary.

## v0.2.1 — #1 [fix][wttj] Parse city in title_city URLs; never treat jobs as remote
- Most Welcome to the Jungle URLs have no job id; their city was lost and an empty
  location counted as remote (a San Francisco job got through).
- Corporate-IT titles excluded in the example profile.

## v0.2.0 — #2 [feat][sources] Add Arbeitnow (Germany/Berlin jobs, public API)

## v0.1.0 — everything before pull requests
- Sources: Remotive, Remote OK, Himalayas, Jobicy, We Work Remotely, Working Nomads,
  EU Remote Jobs, Hacker News, Landing.jobs, 4dayweek, StartupMap, Berlin Startup Jobs,
  Welcome to the Jungle, LinkedIn, Indeed, company career pages (Greenhouse, Lever,
  Ashby, Personio, Recruitee).
- Profiles with title groups, required and excluded words, on-site cities, remote
  regions, language filters; duplicate detection across portals.
- Gmail alerts (password in the macOS Keychain), launchd scheduling with safety rules,
  quiet/verbose progress, weekly summary with near misses, source health warnings,
  work-mode hints for on-site/hybrid jobs.
