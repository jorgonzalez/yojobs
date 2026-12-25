# yojobs

A local, scheduled job alert: it searches many job sites and company career pages,
filters the jobs by your keywords and location rules, and emails you each new match
once, with no cloud service involved.

- **Sources:** about 15 job boards (remote boards, European/startup boards, Hacker News,
  LinkedIn, Indeed) plus company career pages on Greenhouse, Lever and Ashby.
- **Filters:** AND / OR / NOT keywords, required words anywhere in the ad (e.g.
  "Kubernetes"), on-site cities and allowed remote regions.
- **Email:** one message per run with only the jobs you haven't been sent before,
  readable on any device.
- **Scheduling:** macOS launchd, a few times a day, only while the laptop is on.

## How to install

### What you need

| | |
|---|---|
| A Mac | macOS; automatic runs use launchd and the password lives in the Keychain (Linux isn't supported yet) |
| [Homebrew](https://brew.sh) | installs Python, git and (optional) Ollama; see [Installation](https://docs.brew.sh/Installation) |
| Python 3.10 or newer | installed in step 1 |
| git | to download yojobs and update it later; installed in step 1 |
| A Gmail account with 2-step verification | yojobs sends the alerts through it (step 5) |
| Optional: 16 GB RAM and 13 GB disk | only for the CV match with a local AI model ([CV match](#cv-match-optional)) |

yojobs's Python packages go into a `.venv` folder inside yojobs, so nothing else is
installed system-wide.

### Steps

1. **Install Python and git** (Terminal):

   ```sh
   brew install python@3.12 git
   ```

2. **Get yojobs** (any folder you like, e.g. your home folder):

   ```sh
   git clone https://github.com/jorgonzalez/yojobs.git
   cd yojobs
   ```

3. **Install its packages** into `.venv` inside the yojobs folder:

   ```sh
   python3.12 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```

4. **Create your configuration** from the examples:

   ```sh
   cp -R config.example config
   ```

   Then edit two files (any text editor, e.g. `open -e config/settings.yaml`):
   - `config/settings.yaml`: under `email:`, set `username` (your Gmail address) and
     `to` (where alerts go; can be the same address).
   - `config/profile.yaml`: what you're looking for (title words, places, exclusions;
     see [Search profiles](#search-profiles-configprofileyaml)).

5. **Store the Gmail password in the Keychain.** Create an App Password at
   https://myaccount.google.com/apppasswords (needs 2-step verification), then run this
   with your address and paste the App Password when asked (spaces are ignored):

   ```sh
   security add-generic-password -U -s yojobs-smtp -a you@gmail.com -w
   ```

   The address must be the same as `username` in step 4. The password lives only in
   the Keychain, never in a file.

6. **Try it.** A preview prints matching jobs and sends nothing; the second command
   sends your first email:

   ```sh
   .venv/bin/python -m yojobs --source remotive    # one job site, quick
   .venv/bin/python -m yojobs --email              # all sites; emails the matches
   ```

7. **Turn on automatic runs** (a few times a day; see [Automatic runs](#automatic-runs-launchd)):

   ```sh
   ./scripts/install-launchd.sh
   ./scripts/status.sh             # check: agent installed, today's runs
   ```

8. **Optional: CV match.** See [CV match](#cv-match-optional).

To update yojobs later: `git pull` in the yojobs folder, then
`.venv/bin/pip install -r requirements.txt`. Your `config/` is never touched.

### Configuration (`config/`)

| file | what's in it |
|---|---|
| `settings.yaml` | how yojobs runs: look-back, schedule, email, database, weekly summary, health, logs |
| `profile.yaml` | what you're looking for: title words, required and excluded words, places, languages |
| `blocklist.yaml` | companies you never want to see; company lists to warn about or block |
| `sources.yaml` | which portals are on/off, and their options |
| `searches.yaml` | LinkedIn/Indeed search terms × places |
| `companies.yaml` | company career pages, by hiring system |
| `applications.yaml` | optional: the jobs you applied to and their status ([Your applications](#your-applications-optional)) |
| `matching.yaml` | optional CV match with a local AI model (off by default) |

Every `.yaml` file in `config/` is read; the same setting in two files is an error.
`config/` is git-ignored: your email address and searches never go into the repo.
`config.example/` documents every option and has more example profiles.

Older setups with a single `config.yaml` still work (used when there's no `config/`).
To convert one: `.venv/bin/python -m yojobs --split-config` writes `config/` and checks
that it loads to exactly the same configuration before keeping it.

### Email

Gmail setup: step 5 of [How to install](#how-to-install). Other providers work too
(`smtp_host` / `smtp_port` in `config/settings.yaml`); the password is always read from
the Keychain entry `yojobs-smtp` for your `username`.

## Run

```sh
.venv/bin/python -m yojobs                      # preview: all enabled sources, nothing saved
.venv/bin/python -m yojobs --source jobicy      # one source (repeatable)
.venv/bin/python -m yojobs --days 7             # override max_age_days
.venv/bin/python -m yojobs --all                # no keyword filter (debug)
.venv/bin/python -m yojobs --email              # email jobs not sent before, then remember them
.venv/bin/python -m yojobs --email --days 30    # catch-up email for the last month
.venv/bin/python -m yojobs --weekly             # preview the weekly summary (add --email to send it)
.venv/bin/python -m yojobs --applications       # your applications (--applied <link>, --set-status <link> <status>)
```

Preview mode prints matches sorted by score, then date, and marks jobs not emailed yet
with `*`.

Progress goes to stderr; results go to stdout:
- default: one status line, redrawn in place, showing the portal being checked and
  what it's doing (`[3/15] himalayas · search: Kubernetes`). Only errors and the
  summary get lines of their own.
- `-v` / `--verbose`: every step on its own timestamped line (every search, page and
  company board).
- scheduled runs are always verbose, so `~/Library/Logs/yojobs.log` has the full detail
  (with the date on every line).

Logs (`logs:` in `config/settings.yaml`): each scheduled check deletes lines older than
`keep_days` from `yojobs.log` and `ollama.log`, and keeps each file under `max_mb`
(default 2 MB without settings; the newest half is kept). The files are rewritten in place,
so launchd and `ollama serve` keep writing to them.

The first run (empty `seen.sqlite`) looks back `first_run_days` (30) instead of
`max_age_days` (3).

Only one run at a time: manual and automatic runs share a lock. A second run started
while one is going stops immediately with a message.

## Automatic runs (launchd)

```sh
./scripts/install-launchd.sh      # install / reinstall
./scripts/uninstall-launchd.sh    # remove
```

launchd starts `yojobs --scheduled` every 10 minutes and at login (its timer doesn't fire
while the Mac sleeps, so frequent checks mean a due run starts soon after waking; a check
that finds nothing due exits immediately and is logged at most once an hour).
yojobs only runs (with `--email`) when due per `schedule:` in `config/settings.yaml`:
between `earliest` and `latest`, at most `max_runs_per_day`, at least
`min_gap_hours` apart. Missed runs are not caught up and each day starts fresh.
Each run looks back to the previous run, so a weekend off loses nothing.

Safety:
- a lock prevents overlapping runs (an automatic run skips if another run is going)
- a run where every source fails (e.g. no Wi-Fi yet after wake) or the email fails
  is not counted and is retried on the next tick
- the log is trimmed above 2 MB

### Is it running?

| What you want to know | Command |
|---|---|
| Everything at once: run in progress, today's runs, next run, agent | `./scripts/status.sh` |
| Follow the log | `tail -f ~/Library/Logs/yojobs.log` |
| Is the launchd job loaded, did it exit cleanly? | `launchctl print gui/$(id -u)/local.yojobs \| grep -E "state\|runs\|last exit"` |
| Is a run going right now? | `pgrep -fl yojobs` |
| Would it run now, and why (not)? | `.venv/bin/python -m yojobs --check-schedule` |
| When did successful runs happen? | `cat schedule_state.json` |

`state = not running` is normal between ticks. If the log shows
"Operation not permitted", macOS is blocking background access to the folder (e.g.
`~/Documents`): grant Python access in System Settings → Privacy & Security, or
move the repo elsewhere and reinstall.

## Search profiles (`config/profile.yaml`)

A job is reported if it passes **any** profile. Checks, in order:

| key | meaning |
|---|---|
| `exclude_titles` | drop the job if any of these appear (searched in `exclude_in`, default: `match_in`); a list, or named groups of lists |
| `ad_must_mention` | every entry must appear in the ad (searched in `ad_must_mention_in`); `"a\|b"` = either word |
| `where: onsite_cities` | on-site / hybrid jobs are kept only in these cities (any work mode is fine there). The city can be in the job's location or in a `Location:` line of the ad ("Location: Tampere, Finland / Berlin, Germany", when the board lists only the first office) |
| `where: remote_regions` | remote jobs must be open to one of these (e.g. Germany, Europe, Worldwide) or say plain "Remote"; empty = anywhere. A "remote" job whose ad asks for regular office days ("2 office days a month", "3 days a week in the office", "our hybrid model") counts as hybrid: its office must be in `onsite_cities`. A remote job whose ad limits it elsewhere ("remote in the UK", "candidates must be located in the US", "UK only", also a stated "preference") is dropped, even if the job board says "Europe". A job with no work mode from its board and a location like "Germany" (no city) counts as remote when its ad offers remote work ("fully remote", "working remotely … across Europe", "remote-first"; not "2 days remote a week") |
| `title_must_have` | named word lists; the `match_in` text needs one word from **each** group (AND between groups, OR inside) |
| `title_any` | extra OR words; each distinct match adds +1 to the score |
| `min_score` | at least this many distinct matches (groups + `title_any`) |
| `match_in` | fields to match: `title`, `description`, `tags`, `company`, `location` |
| `skip_ad_languages` | drop ads written in these languages, e.g. `[de]` (bilingual ads are kept) |
| `skip_if_requires` | drop ads requiring fluency, e.g. `[German]` ("fluent German", "Deutsch C1"; not "German is a plus") |

Matching is case-insensitive and whole-word; a space also matches a hyphen.
The older key names (`groups`, `all_of`, `none_of`, `any_of`, `all_of_in`, and
`onsite_cities` / `remote_regions` without `where:`) still work.

To never hear from some companies (already applied, not interested), list them under
`blocked_companies:` in `config/blocklist.yaml`. Case, spaces and legal suffixes are
ignored, so `GetYourGuide` also blocks "Get Your Guide GmbH". Blocked jobs are never
emailed and never listed as near misses.

For longer lists, keep the names in files and say what to do with them, under
`company_lists:` in the same file. `warn` emails the jobs as usual with a "⚠ label" note
(also on weekly near misses); `block` treats the names like `blocked_companies`:

```yaml
company_lists:
  - file: company_lists/narnia.txt    # relative to config/
    label: Narnian company
    action: warn                      # warn | block
```

`config/company_lists/narnia.txt` has one company per line, other names after `|`, and
`#` comments: `Cair Paravel Systems | Cair Paravel   # founded in Narnia, HQ in Archenland`.
Only whole names match (after the same clean-up), so a short name like "Via" doesn't
hit "Viaplay".

Sources without job descriptions (marked below) list only titles. For jobs whose title fits,
yojobs opens the ad once to fill in the text, and the location / work mode when the source
has none: through the Greenhouse, Lever or Ashby API when the link points there, from the
data embedded in 4dayweek's job pages, or from the page's schema.org JobPosting (Welcome to
the Jungle, many company sites). At most 10 ads per run, with pauses; a site answering
403/429 isn't asked again that run. When the ad can't be read, the job is kept and marked
"<word> not verified" in the email.

A job whose ad states its level gets a note next to the matched words: `⚠ IC role (no reports)`
("This is an individual-contributor role", "no people management responsibilities") or
`⚠ manages managers` ("leading leaders", "managing Engineering Managers", "through the Team Leads").
Only explicit wording counts, and it is a note, never a filter.

Each job also gets a `Reviews: Kununu · Glassdoor` line: search links for the company's
employer reviews (legal forms such as GmbH or Inc. left out). yojobs never opens these pages,
since both sites block scripts; you open them in your own browser.
When an aggregator files a job under the wrong company but links to the employer's own
Ashby, Greenhouse or Lever board, the board's name is used (the email notes the old one).

On-site / hybrid jobs get a work-mode hint next to the location, e.g.
`Berlin (hybrid · 2-3 office days/week)`. It comes from the job board when it states
the mode (Greenhouse, Lever, Ashby, StartupMap), otherwise from the ad text in English
or German ("3 days a week in the office", "2 Tage pro Woche im Büro"). When the ad
gives a number of office days, that number decides: under 5 is hybrid, 5 is on-site.

For remote jobs the location means where you may live, so "Remote · Cork, Ireland"
or "Remote, USA only" are dropped unless the region is allowed.

See `config.example/profile.yaml` for complete examples: a platform/infrastructure leadership
profile (active), a remote Python backend developer, data engineering in Munich, and
frontend roles at specific companies.

## Weekly summary, near misses and source health

Real runs (`--email` and scheduled runs) keep a small history in `seen.sqlite`:

- **Weekly summary** (`weekly:` in `config/settings.yaml`): once a week, with the first scheduled
  run on or after `day`, an extra email with runs, jobs checked and emailed, and a
  status table of every source. It's also how you know yojobs is still running.
- **Near misses** (in the weekly email): jobs that passed every rule except the
  required words (`ad_must_mention`), e.g. a platform leadership job whose ad never says
  Kubernetes. Each is listed once; jobs already emailed as matches are left out, and so are
  the same company's near-identical titles (with the same company-name rules as [Duplicates](#duplicates)). Before the email, stored near misses are checked
  again against today's title rules (exclusions, title words, language), so a rule added
  since they were found also keeps them out (and out of the CV scoring). Ads on Greenhouse,
  Lever, Ashby or Personio are also checked through the board's public API: one that's
  gone is left out ("N more already closed"). Other sites (LinkedIn...) aren't checked.
  With CV matching on, up to `near_misses_scored` (15) of them get a CV match score
  and are listed best first.
  A near miss whose CV match reaches `near_miss_min_score` (75, in `matching.yaml`; 0 = off)
  doesn't wait for the weekly email: it goes out with the next alert, marked
  "near miss: no Kubernetes in the ad" (up to `near_misses_per_run`, 5, scored per run).
  A near miss kept only because its ad text was missing ("ad text not available", e.g.
  LinkedIn refused the job page) is opened again whenever a later run finds it, for 14 days:
  if the text arrives and the ad passes, it's emailed as a normal match; otherwise the near
  miss gets its real reason.
- **Board discovery** (in the weekly email): companies from your recent matches and near
  misses are checked once for a public job board on the six hiring systems; found boards
  are suggested with the line to add to `config/companies.yaml` (`discover_boards`, 0 = off).
- **Searches** (in the weekly email): matches and near misses per LinkedIn / Indeed /
  StepStone search over the last 7 days, including searches that found nothing, to see
  which searches earn their place.
- **Source health** (`health:`): a source that errors or returns 0 jobs for
  `failed_runs` runs in a row (usually because the site changed) triggers one
  warning email, sent even when there are no new jobs. Runs where every source
  fails (no internet) don't count.
- **Company boards** are checked one by one: a board that fails `failed_runs` runs
  in a row (e.g. 404 because the company moved to another hiring system) triggers
  one warning, and every board that failed during the week is listed in the weekly
  email. So is every board that answers but has had no jobs at all for 30+ days
  (the company may have moved to another system and left the old board up, empty).

## Your applications (optional)

Off unless you turn it on: nothing about applications appears anywhere until
`config/applications.yaml` exists. `--applied <link>` creates it, or copy
`config.example/optional/applications.yaml` (not copied into use by the install step).

`config/applications.yaml` (personal, git-ignored) lists the jobs
you applied to: company, title, link, `applied` date, `status` (applied, interview, offer,
rejected, withdrawn, no answer), `updated` (when the status last changed), `stages` (what
happened, oldest first: `2026-11-10 interview invite`), notes and optional `found_by`. Edit it by hand, or:

```sh
.venv/bin/python -m yojobs --applied <link>               # title + company from yojobs' records
.venv/bin/python -m yojobs --applied <link> --company "Acme" --title "Platform Lead"
.venv/bin/python -m yojobs --set-status <link> interview  # or the company name instead of the link
.venv/bin/python -m yojobs --applications                 # summary + one line each
.venv/bin/python -m yojobs --applications --html          # + config/applications.html, opened
```

`--applications` prints the counts, then the list (`--set-status` also adds a stage):

```
Since 2 Nov: 4 applications — 1 applied, 1 interview, 2 rejected (1 to follow up)
Reached an interview or more: 2 of 4 (50%)

applied  company              role              status     last stage
2 Nov    Acme GmbH            Platform Lead     rejected   rejection (20 Nov)
```

The terminal table shortens long names and shows only the last stage. `--html` also writes
`config/applications.html` (git-ignored, no network needed) and opens it: every application,
oldest first, with all its stages, notes, days without an answer, and whether yojobs had emailed
you the job, or listed it as a near miss in a weekly email, before you applied ("found by": same
link, or same company with a similar title).
Click a column header to sort by it (again to reverse). Set `found_by: yojobs` or
`found_by: outside` on an application to override the "found by" guess.

A new match you already applied to gets "⚠ you applied 2 Dec (rejected)" in the email (same
link, or same company with the same or a similar title; applied twice: the latest).

**Jobs you've seen before.** A company sometimes reposts or edits an ad under a new title
(e.g. "(Senior) Engineering Manager, Infrastructure" becomes "Engineering Manager,
Infrastructure & Operations"). yojobs compares the ad text with the earlier ads of the same company
(emailed jobs and near misses, any age): mostly the same text under another title is the same job.
Such jobs are still emailed, so you see the change, but in their own
section at the end, "Jobs you've seen before (reposted or changed)", each with what it was
(`was "…" · near miss 23 Nov`) and, if you applied, where your application stands. Applying alone
doesn't put a job there: a new match you applied to comes as an ordinary match with its "⚠ you applied"
note. The subject says "2 new jobs + 1 seen before". This works without `applications.yaml` too.

Two more cases come back once, in the same section, although yojobs had already sent them:
- **Changed ad:** the same link, but less than 70% of the ad text is still the same as when it was
  emailed (`ad changed since it was emailed 4 Feb (was "…")`). Small edits don't count. Jobs emailed
  before ad texts were saved get their text saved quietly on the next run, and are compared from then on.
- **Changed title:** the same link, or the same company with a similar title, now under a title that
  no emailed job of the company had (`title changed since it was emailed 4 Feb (was "Director of …")`).
  Case, punctuation and "(m/f/d)" don't count.

These checks also cover fitting jobs of companies you applied to whose ads are older than the run's window.
The weekly email lists the open
applications under the same counts, with "follow up?" after 10 days without news (a status change
or a new stage).

**Archiving.** An open application (applied or interview, never an offer) with no news for 45 days
is archived by the next run: its status becomes "no answer" and a stage says why
(`2027-02-15 archived: no news for 45 days`). The run's log says so, and the next weekly email lists
it under "Archived this week". Change the number of days, or turn it off with 0, in `config/settings.yaml`:

```yaml
archive_applications_days: 45
```

## CV match (optional)

yojobs can rate each new job against your CV with a local AI model through
[Ollama](https://ollama.com), so nothing leaves your Mac. It's off by default.

1. Install Ollama, start it and download the model (13 GB; ~16 GB RAM needed):
   ```sh
   brew install ollama
   ./scripts/ollama-ctl.sh start
   ollama pull gpt-oss:20b
   ```
2. Put your CV in `cv/` (git-ignored) as a `.md`, `.txt`, `.docx` or `.pdf` file (any name;
   with several files there, the newest is used, or name it with `cv_file:` in
   `config/matching.yaml`; `wishes.md` and `personal_info.md` never count as the CV)
   (PDF needs `.venv/bin/pip install pypdf`). Optionally add `cv/wishes.md`: what you
   want and don't want; the score takes it into account.
3. Set `enabled: true` in `config/matching.yaml`, then check the setup:
   `.venv/bin/python -m yojobs --cv-check`

The model doesn't invent a number: it rates the criteria in `criteria:` (1 to 5 of
`role`, `skills`, `seniority`, `gaps`, `wishes`; default `[role, skills]`) on fixed
scales, and yojobs computes the score (fit criteria averaged, `wishes` multiplies, so a
job that conflicts with your wishes stays low). `cv/wishes.md` is only used when
`wishes` is in the list. By default Ollama unloads the model after each answer
(`keep_alive: 0`), so every ad is computed from scratch and the same ad gets the same
score run after run; with the model kept loaded (e.g. `keep_alive: 5m`, about twice as
fast) gpt-oss resumes from the previous prompt's cache and can rate the same ad
differently. To try other
criteria for one run: `--match <ad> --criteria skills,seniority,gaps,wishes`.

Each new job then gets a line like `CV match 83% · role: good · skills: strong · strong: … · gaps: …`
plus a one-line summary, and the email lists the best matches first. The score never hides a job. Only
jobs about to be emailed are scored (~40 s each on an M2), each one once; jobs
without ad text get no score. If Ollama isn't running, the email just has no scores.

### Scoring one job ad: `--match`

```sh
.venv/bin/python -m yojobs --match https://jobs.ashbyhq.com/company/<id>   # a link
.venv/bin/python -m yojobs --match ~/Downloads/job.pdf                     # .txt .md .pdf .docx .html
pbpaste | .venv/bin/python -m yojobs --match -                             # copied text
```

Prints the ad's title, company, place and how much text was found, then the CV match
(score, strengths, gaps, summary). Nothing is saved or emailed, and it works even when
automatic matching is off (it needs the CV and Ollama). Links to Greenhouse, Lever,
Ashby, Personio and Recruitee use their official APIs; other pages are read from their
embedded job data or visible text. If a site blocks it (e.g. StepStone job pages),
save the page from the browser (File → Save As… or Print → Save as PDF) and pass the file.

### Starting and stopping Ollama

Ollama doesn't have to run all the time. From your yojobs folder:

```sh
./scripts/install-ollama-prompt.sh   # after every login: "Start Ollama for the yojobs CV match?"
./scripts/make-ollama-app.sh         # an "Ollama" icon on the Desktop: double-click to start/stop
./scripts/ollama-ctl.sh status       # or start / stop, from the terminal
```

The login question closes by itself after 2 minutes and isn't shown if Ollama is
already running; remove it with `./scripts/uninstall-ollama-prompt.sh`. The Desktop
app calls the scripts in the folder it was created from, so create it from the
folder yojobs runs in (re-run the script if you move the repo). You can drag it to
the Dock. Ollama's own log: `~/Library/Logs/ollama.log`.

## Duplicates

A job is never emailed twice: its URL is remembered forever, and its normalized
company + title for `dedupe_days` (default 60), which catches reposts and the same
job on another portal. Retitled copies count too: same company and titles sharing
more than 65% of their words (bracketed parts count when both titles have them). Normalization
drops legal suffixes (GmbH, Inc, B.V....), gender tags like (m/w/d), location tails like
"- Remote, Germany", and expands Sr/Jr/Mgr. Sites shorten company names differently, so a name
that is the first words of the other counts as the same company ("Acme" and "Acme Software",
"Globex" and "Globex & Partners"; the shorter one needs at least 4 letters). A job emailed from an
Ashby, Greenhouse or Lever link also counts under that board's company, even if the site that listed
it named another one.

Copies of another company's ad aren't emailed either (`copy` in the log): the same title
under another company name whose ad keeps naming the original company (a reposter put
Scout24's "Lead Platform Engineer" on StepStone with "Why Scout24?…"), or a similar title
with mostly the same ad text. The ad text of emailed jobs is kept for this comparison.

After an `--email` run, the log lists every match with what happened to it, then a summary,
so "emailed 0 new of 2 matches" explains itself:

```
  matches:
    sent       Learnbox — Hands-on Engineering Manager, Infrastructure (himalayas)  → already sent 17 Nov
    duplicate  Learnbox — Hands-on Engineering Manager DevOps (arbeitnow)  → same job as "Hands-on …" (himalayas) in this run
  summary: 2 matches: 0 new, 1 already sent before, 1 duplicate in this run
```

## Sources

| name | type | notes |
|---|---|---|
| remotive | JSON API | max ~4 requests/day; public feed is 24h delayed and small |
| remoteok | JSON API | latest ~100, mostly US-focused; terms: credit Remote OK + link to the job |
| himalayas | JSON API | keyword search (one query per `ad_must_mention` word); rate-limited, ~2 min |
| jobicy | JSON API | latest 100; optional `geo` |
| weworkremotely | RSS | optional category feed `url` |
| workingnomads | JSON | latest ~35 |
| euremotejobs | homepage HTML | feed/API disabled by owner; latest ~60 jobs; job page opened only for matches |
| euroremotejobs | WP Job Manager feed | euroremotejobs.com (not euremotejobs): newest 100 jobs per run |
| jobspresso | WP Job Manager feed | only the newest 10 per run (robots.txt disallows feed URLs with `?`) |
| hackernews | HN Search API | monthly "Who is hiring?" threads (latest 2); first line `Company \| Role \| Location \| REMOTE (EU)` parsed |
| landingjobs | JSON API | EU tech, many on-site/hybrid |
| 4dayweek | RSS | titles only; ad text, location and work mode from the job page |
| startupmap | JSON | ~16k EU startup jobs in one request; ad text from the linked ad |
| arbeitnow | JSON API | jobs in Germany (many Berlin, ~1/3 in German); 300 per page, ~20 s for 30 days |
| berlinstartupjobs | RSS | teaser only; full page fetched for title matches |
| welcometothejungle | sitemaps | sitemap URLs: Berlin jobs; ad text from the job page for fitting titles |
| companies | Greenhouse / Lever / Ashby / Personio / Recruitee / Teamtailor | company career pages, listed in `config/companies.yaml`; ~2 min for 137 companies |
| remoterocketship | job sitemaps | English sitemaps; jobs open to Germany/Europe/EMEA/worldwide; job page only for new candidates |
| remotecom | search pages | remote.com/jobs: `only: [remotecom]` terms; where they hire, work mode, salary; full ad for candidates |
| stepstone | search pages | `searches.yaml` terms in cities (no remote searches); excerpt + skills only, job pages not opened; ~1 min |
| linkedin | jobdrop | searches in config; descriptions fetched only for title/location matches; 20–40 s between searches and 8–15 s between job pages (`search_pause`, `page_pause`); a job page LinkedIn refuses (429) gets its ad text from freehire's copy of the same posting instead (its API, up to `freehire_fallback_max`, 10, per run; `freehire_fallback: false` = off); ~15–20 min |
| indeed | jobdrop | one Indeed country per config; descriptions included; fast |
| freehire | JSON API | [freehire.me](https://freehire.me): open-source search over ~4.9M tech jobs, incl. Workday / SmartRecruiters / SuccessFactors boards; 2 title searches × Germany / remote EU-worldwide, full ad text, jobs new since the last run; reposts from other job sites left out; free for personal use |
| stapply | Parquet dataset | **optional, off by default**: [Stapply's open job dataset](https://storage.stapply.ai/jobs/v1/manifest.json) (MIT, refreshed daily); needs `.venv/bin/pip install duckdb`; see below |

Any source can be limited to its first N runs a day with `runs_per_day` in
`config/sources.yaml` (the example sets LinkedIn to 1, since it throttles heavy use); a
throttled run counts too (no second try the same day; the next day continues where it
stopped and looks back far enough, see below), and `--source <name>` always runs it.

LinkedIn can also do only part of its searches per run: `searches_per_run: 2` runs the
next 2 in line (the saved rotation continues where the last run stopped). Each search
looks back to its own last complete run (+2 h, at most 7 days), so a search that runs
every third day still covers all three days.

LinkedIn and Indeed remote flags are unreliable, so outside your on-site cities a job
from them only counts as remote if its location/title/description clearly says so
(`yojobs/remote.py`); jobs remote only per description are marked "check".

Stapply (experimental) reads the daily job dataset Stapply collects from ~90 hiring
systems and job boards. DuckDB reads only the needed columns of each slice's Parquet file
(a few seconds per slice; its HTTP extension is kept in `.duckdb/` in the project). Each
daily snapshot of a slice is read once: light columns of jobs in Germany or remote posted
since the last read, then the ad text only for jobs whose title and place fit. The dataset gives
some BambooHR jobs only "Remote" where the board says "Pakistan (Remote)"; for those (up to 10 a
run, 2-4 s apart) yojobs reads the country from BambooHR's public job page, so the place rules can
judge it. The default
`slices` are bamboohr, smartrecruiters, workable, workday, join_com and eures, leaving out
the systems yojobs already reads directly (Greenhouse, Lever, Ashby, Personio...). Its jobs record the slice as the search, so the weekly
Searches table shows what each slice brought; in a 30-day trial it found about one extra
match, so treat it as a trial and switch it off if the table stays at 0/0.

Not supported: sites that block automated access (e.g. hiring.cafe, Wellfound).

### Adding a company

Find its jobs page, take the id from the address, and add it to the right list in
`config/companies.yaml`:

| jobs page | list in companies.yaml |
|---|---|
| `job-boards.greenhouse.io/<id>` | `greenhouse` |
| `job-boards.eu.greenhouse.io/<id>` (Greenhouse's EU servers) | `greenhouse`, written `eu:<id>` |
| `jobs.lever.co/<id>` | `lever` |
| `jobs.eu.lever.co/<id>` (Lever's EU servers) | `lever`, written `eu:<id>` |
| `jobs.ashbyhq.com/<id>` | `ashby` |
| `<id>.jobs.personio.de` | `personio` (for `.jobs.personio.com` write `<id>.com`) |
| `<id>.recruitee.com` | `recruitee` |
| `<id>.teamtailor.com` (or a company's own career site "powered by Teamtailor") | `teamtailor` (id, or the career domain) |
| `<id>.pinpointhq.com` (or a company's own career site run by Pinpoint) | `pinpoint` (id, or the career domain); no posting dates, so the company name comes from the domain |
| `jobs.deel.com/<id>` (Deel's hiring system) | `deel`; one page per company holds every job. Deel's own page lists jobs without the ad, so the ads of up to 5 fitting jobs per run are opened |

SmartRecruiters and Workable aren't supported: SmartRecruiters' API robots.txt only
allows LinkedIn's bot, and Workable rate-limits after a handful of requests.

### Adding a source

Create `yojobs/sources/<name>.py` with `fetch(cfg, since) -> list[Job]`, register it
in `yojobs/sources/__init__.py`, and add `<name>: on` to `config/sources.yaml`.

## Tests

The same tests run on GitHub (Actions) for every pull request and push to `main`;
the result shows as a check on the pull request.

```sh
.venv/bin/python -m unittest discover tests
```

## Versions

`yojobs --version` prints the version. Every merged pull request is one version,
tagged `vX.Y.Z` on its merge commit and listed in [CHANGELOG.md](CHANGELOG.md):

- PR titles follow `[type][scope] summary` (max 80 characters)
- `[feat]` raises the minor version (0.5.0 → 0.6.0); `[fix]`, `[docs]`, `[chore]`... the patch (0.5.0 → 0.5.1)
- the PR itself bumps `__version__` in `yojobs/__init__.py` and adds its CHANGELOG entry;
  after merging, the merge commit gets the tag

## License

GPL-3.0, see [LICENSE](LICENSE).
