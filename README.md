# MotoGP Race Results Downloader

Downloads comprehensive MotoGP weekend data — **all sessions, lap-by-lap times, and sector splits** — from the official public API and timing PDFs, and exports everything to a formatted Excel workbook.

## New-engine dashboard preview

[Classic dashboard](https://motogp-data.com/) ·
[Paddock — new engine](https://motogp-data.com/paddock/) ·
[Preview revision](https://motogp-data---preview.bluehill-35b09ccb.swedencentral.azurecontainerapps.io/)

The React/TypeScript + FastAPI preview runs alongside the classic Streamlit app,
using the same read-only, managed-identity Azure SQL connection. Paddock now opens
on **Marc Marquez's rider profile**, with a searchable page for every rider in
the recorded championship/race archive. Each profile features official final
titles, recorded GP wins and podiums, separately counted Sprint wins, signature
venues and at least two charts. Marc also has a dedicated verified comeback
chapter. Career counts describe the stored archive, not certified complete
career totals; final titles never include standings to date. Profiles lead with
race achievements instead of a numeric title hero when official rank coverage
does not span their recorded seasons. Modern race counts
exclude non-scoring restarts; historical classification evidence may lack points.
Standings-only riders receive official-rank charts instead of invented race counts.
Share a profile with `?view=riders&rider=<rider_id>`; theme parameters persist.
Season-linked titles, career-chart labels and records use the period's class:
500cc through 2001 / MotoGP from 2002, 250cc through 2009 / Moto2 from 2010,
and 125cc through 2011 / Moto3 from 2012. Lineage filters retain their combined
names; the selected season's breadcrumb uses its actual class.
The Classic domain root is unchanged.
Classic's sidebar includes an **Open Paddock App** link with an external-link
icon; it opens the new app in a separate tab without replacing the current analysis.
Paddock's always-visible **Data analysis** shortcut opens Classic in a new tab.

Paddock rider and season links retain the source report's comparison scope.
Selected rider IDs and pit/slow-lap filters are represented in the URL; browser
Back/Forward and **Back to source report** restore local scroll and disclosures.
Historical leading-pair names and timing summary/sector names link to stable
rider identities. Unknown event/session IDs do not silently open another race.
Return locations are local allowlisted report queries, not external return URLs.

Paddock's championship page also shows the leading pair's chronological points
margin when every stored GP has a finite margin, without replacing its
standings-endpoint charts. Incomplete margin histories are omitted rather than
showing a comparison that stops partway through the season. The standard
standings chart pair uses standings points and the top-eight cumulative
progression when available, even after missing inputs are corrected. Source-score
warnings and the featured comeback view retain their existing chart selection.
The pair uses the first
two displayed standings IDs. Signed values are first-ranked rider minus
second-ranked rider, after the last race part of each GP, including preceding
Sprint scores. The additive `/api/championship` `leading_pair` evidence preserves
exact event/session IDs, contributing race parts, and explicit score coverage.
Null scores and missing rider classifications are not zero: affected cumulative
totals and margins remain unavailable thereafter. The finished-session inventory
includes sessions without classifications; it does not reconstruct unimported
calendar events. The chart notes compare each ending total with the displayed
standings, without inferring adjustments or changing official ranks. Hover,
keyboard point actions and a cumulative-points table retain the complete GP
sequence even when mobile axis labels are reduced.

Where GP score history is available, the field-gap lollipop is replaced by
cumulative-points curves for the top eight displayed contenders. Each curve
uses the same explicit-score history as the leading-pair margin, with
rider-specific missing-score gaps and ending-total comparisons. The additive
`contender_points` API field carries the selected IDs and GP totals keyed by
rider ID; the existing `leading_pair` response is derived from that same history.
For a GP whose race parts all have distinct positive `session_number` values,
these declared numbers order the new curves' part provenance and GP endpoint,
even with missing or mixed timestamps. This does not reorder legacy standings
series or session lists. Without complete declared numbering, query order remains
unchanged; UUIDs are not interpreted as declared race-part numbers.
Every GP is a desktop axis tick; narrow charts reduce visible ticks while
retaining all GP points, exact-session actions and the cumulative-points table. Rider colors,
line styles and legend toggles remain consistent with other Paddock charts.

Every championship chart marker has a deliberate source action. Raw session
markers open their exact classification; standings, shares, recovery and
cumulative markers first disclose their actual input cohort. GP progression
sources include every preceding finished RAC/SPR part through the selected GP,
not just that GP's endpoint. Missing classifications are explicitly marked and
never receive fabricated exact-row links. NULL, zero and negative scores retain
their original meaning; legacy curves separately disclose their existing
NULL-as-zero calculation. Standings sources preserve supplied ranks, raw points,
corrections and official source URLs independently of race inputs.

`GET /api/championship/source-evidence` accepts `season`, category family
`category`, optional comma-separated `riders` (explicit empty selects none),
and `metric`: `standings`, `standings_and_wins`, `race_points`, `legacy_curve`,
`cumulative`, `gp_wins`, `gp_other_podiums`, `coverage_classifications`,
`coverage_laps`, `coverage_with`, or `coverage_without`. Curve metrics optionally
accept an exact `through` session ID. `limit` is 1-100 (default 50), with `offset`;
the response provides total count and stable physical record identities. GP
win/podium cohorts retain the original RAC/positive-session-score predicate;
coverage retains the original finished-session inventory, including empty sessions.
Coverage metrics use matching SQL counts and stable SQL pages, retrieving only
the requested rows rather than downloading the full season inventory per page.
Other source cohorts retain their required scored-prefix retrieval.

Results' classification-count and fastest-lap tiles disclose their actual inputs.
The count includes the full classification before table search. Fastest uses
every parsed non-pit lap time and classification best time, marking every tied
minimum without applying other reports' selectable timing filters. Its drawer
reuses the exact session analysis API rather than a different timing metric.
Source drawers page 50 records at a time and retain page, report scope and scroll
on exact-session return or language changes. Selected championship-point
disclosures are restored with them so the source page retains its original
height and scroll position, including browser Back/Forward between language
entries while the charts remain mounted. These actions do not change report
metrics, reviewed finality, or the existing exact circuit-history contract.

Career season bars, comeback/session points and recorded laps expose compact
scoped actions before navigation. Expand **Explore chart points** for keyboard
equivalents; legends still control visibility. Exact session actions use stored
event/session IDs and highlight the requested rider without substituting another
classification. Career wins/podium/appearance actions load bounded paginated
contributing classifications; Grand Prix/Sprint semantics, nulls and partial
coverage remain explicit. Source-return restores the contributing metric scope
and page as local browser state. A changed source-summary/count mismatch is
shown rather than presented as a verified match.

Venue points retain the original display-name grouping while offering each
distinct stored circuit identity separately. Circuit history uses the exact
catalog or normalized name/place key, with category and optional actual-class
and season scope; unknown reference keys never fabricate an outline.
Available session links remain exact, including restarted race parts. Modern
reference layouts are not reconstructions of historical courses. Circuit
pagination and nested source-return chains are preserved locally.

Circuit links retain the exact physical key, year, category, actual class and
language, not an originating event/session. Classic circuit links additionally
omit rider-selection/highlight context, which its circuit-report contract does
not accept. Exact results/lap/sector links retain their session and circuit
membership context.

The Data analysis shortcut opens the matching Classic report using the shared
view/season/category/actual-class/rider/event/session/circuit/selection/language
context. Paddock timing controls are not presented as equivalent to Classic's
fixed methodology: these filter parameters are omitted and the difference is
disclosed beside timing reports. Shared language keys are retained for Classic;
Paddock supports English, Spanish and Italian across its shell and reports;
its theme remains frontend-specific.
Repeated shared keys and inconsistent actual-class scopes are surfaced rather
than silently selecting an alternative identity.

#### Paddock internationalization stages

1. **Foundation and shell (implemented):** `preview-web/src/i18n.ts` provides
   typed message keys/interpolation, complete initial `en`/`es`/`it` catalogs,
   explicit English default and locale number/date helpers. `LanguageProvider`
   exposes these to report components. The top-bar language selector writes
   `lang` to the URL, making reloads, shared links and browser history persistent
   without another storage preference. Unsupported/repeated language parameters
   still produce query errors, with an English shell for unsupported codes.
   Navigation, sidebar, breadcrumbs, top-bar controls/accessibility labels,
   source-return action, footer and shared session headings are translated;
   session dates use the selected locale in UTC. Language changes retain active
   evidence, disclosure/scroll state, canonical IDs, empty rider selections,
   pit/slow filters and theme. Nested source-return links adopt the newly selected
   language; Back/Forward restores the language of the visited history entry.
2. **Static report UI (implemented):** `reportMessages.ts` supplies typed
   English, Spanish and Italian report messages. Rider directory/profile,
   championship and circuit controls, results/timing/sector tables, comparison
   controls, chart metadata/units, keyboard alternatives, evidence drawers,
   pagination, visual-context captions and methodology now use the catalog.
   Locally constructed lap/sector takeaways and chart-point descriptions are
   localized without changing scoring, selection or null semantics. Dates use
   UTC; numbers and lap-duration decimals use the selected locale. Plotly
   substitution tokens stay intact and its numeric separators match the
   language. Evidence focus uses stable `data-evidence` identities rather than
   translated accessible names. Report language follows the selected locale.
   Canonical source labels, names, statuses and quoted evidence remain unchanged.
3. **Dynamic API narratives (implemented):** API routes accept optional
   `lang=en|es|it`, defaulting to English. Unsupported or repeated values return
   422. `preview_i18n.py` uses request-local context and exact authored templates
   in `preview_messages.json` for profile/season narratives, explanatory notes,
   curated correction captions and API errors. Interpolation retains Python
   number specifications, using locale decimal separators; missing translations
   log a warning and fall back to English. Frontend requests follow the selected
   language. Language-only refetches retain report mounts and open evidence;
   aborted/stale requests cannot overwrite a newer selection. HTTP failures
   retain their status, and network failures have localized messages.
4. **Parity gate (verified locally):** catalog/placeholder, interpolation,
   request isolation and evidence-invariance regressions cover all three
   languages. Native Chromium checks exercise the six report surfaces in
   Light/Dark at desktop/mobile widths, translated championship chronology
   charts and tables, evidence focus/counts/nulls, empty selections, URL history,
   source-return and Classic-link language retention. Delayed responses verify
   cancellation and mount preservation; Plotly layout separators localize
   numeric labels without resetting hidden legend traces. These checks use
   deterministic API fixtures, including the actual authored API translators,
   not live SQL or a public deployment. Release integration and deployment
   remain separate gates.

Names, canonical class/category/status codes, exact session labels, IDs, URLs,
artwork credits and reviewed source quotations intentionally retain their
source text. Localization does not rewrite evidence, infer missing scores or
change the lifecycle/coverage interpretation.

Lap and sector takeaways recompute from the selected riders and current pit/slow-lap
filters. Lap medians require at least two included timed laps per rider and are
not matched-lap or causal pace comparisons. Best-sector sums are theoretical
combinations, not actual laps; sector table gaps retain the all-rider filtered
session benchmark. Sample counts, direct rider labels and one best-included-lap
annotation keep comparisons explicit. Close pre-1990 official standings without
a timeline use a directly labeled score pair and field-gap bars, preserving
official ranks, ties, decimals and source notes.
Profile/directory race numbers fall back to the latest positive classification
number when the rider record is empty; Valentino Rossi's identity uses #46.
This read-only presentation fallback does not rewrite historical session numbers.
Riders with no known number remain unassigned; number artwork availability is separate.
Rider season tables include **Q2 poles** (available first-place Q2 finishes, not
complete historical or penalty-adjusted grid poles). Supported coverage begins in
2013 for MotoGP and 2019 for Moto2/Moto3. Zero requires classified Q2 evidence;
missing evidence displays an em dash. Cell tooltips identify the rider's available
Q2 event count, and the page-bottom methodology explains partial coverage.

`GET /api/riders/{rider_id}/race-evidence` exposes the recorded rows behind profile
counts. `metric` accepts `gp_wins` (default), `gp_podiums` (including wins),
`gp_other_podiums`, `gp_appearances`, `sprint_wins`, or `sprint_appearances`.
Optional `season`, family `category`, canonical `class`, `event`, `session`, and
`circuit` filter the same records. The response is `{metric, total, limit, offset,
records}`; `limit` is 1–100 (default 50), and `offset` is nonnegative. Results
retain event/session IDs, actual class, circuit key, position, points, status and
source kind, with external evidence URL when available. They use the profile's
finished-session and modern scoring rules; historical missing points stay null.
Totals describe the filtered stored records, not certified career completeness.
Venue totals retain their existing name grouping and include `circuits` breakdowns
by physical circuit key; missing circuit names have a null key. Event, session
and analysis metadata also expose circuit keys or actual classes where available.
`GET /api/circuits/{circuit_key}/events` returns paginated event history for a
family, optionally filtered by season and canonical class. Each event includes
its available finished sessions and their exact IDs and class; the endpoint
matches stored circuit name/place through the shared catalog, not event labels.
Pagination bounds the response; matching currently scans candidate event metadata.
`GET /api/circuits/{circuit_key}/context` returns reference facts and the 2026
outline only when the key exactly matches a catalog ID. Unknown keys return
`not_collected`; no historical circuit layout is inferred.

`GET /api/evidence/classifications` provides paginated contributing rows for a
required `season`, family `category` and `metric`. `reliability` includes race
classifications regardless of session status; its optional `outcome` is
`finished`, `dnf`, `dnf_lap_1`, `dns`, or `other` (including null status).
`team_points` includes positive race/Sprint points; `constructor_points` includes
race/Sprint records with a known effective constructor, including null points;
`constructor_wins` includes finished race P1s. `coverage_classifications` counts
finished race classifications. These reproduce Classic's effective-view input
scopes, not the profile's scoring guard. Optional `class`, `rider`, `event`,
`session`, `team` and `constructor` filter by canonical class or IDs; constructor
ID may be null even when the aggregate constructor name is known.
Classic rider-profile scopes are separate: `classic_career_sessions`,
`classic_gp_appearances`, `classic_gp_wins`, `classic_gp_podiums`,
`classic_sprint_appearances` and `classic_sprint_wins` retain all session statuses
and do not apply Paddock's scored-session guard. Scope them by rider ID and query
each selected season and family separately.
`qualifying_input` and `grid_race_input` expose the finished Q1/Q2 and race/Sprint
source rows used by the Classic qualifying proxy. They are inputs, not validated
grid positions.

`GET /api/events/{event_id}/qualifying-grid-evidence?class=MotoGP` returns the
Classic qualifying proxy's validated starter records for one event and actual
class. `category` selects the family; `race_type` is `both`, `RAC`, or `SPR`.
Optional `session`, `rider` and `max_grid` filter only after the complete qualifying
and race fields have been validated. `metric=finishers&max_finish=N` selects the
numerator of a top-N conversion; the default `metric=starters` is its denominator.
Rows retain finish status, source, exact IDs and proxy `grid_pos`; Q1/Q2 session
IDs and rejected race session IDs are returned separately. The proxy is a
qualifying-order approximation, not an actual or penalty-adjusted grid.
Unsupported formats and incomplete fields do not produce inferred positions.
Results are paginated; validation reads the full event/class cohort first.
`GET /api/riders/{rider_id}/q2-evidence?season=2026&category=premier` exposes
the rider profile's separate recorded-Q2-poles method. `metric=poles` (default)
returns one event/class group per recorded Q2 win; `metric=observed` includes
other valid classified Q2 events. Duplicate consistent sessions count once;
conflicting positions suppress that event. Raw rows are included with a
`contributes` flag, and `observed_events` records the filtered coverage count.
Unsupported formats, missing evidence and profile-absent seasons are not inferred.

`GET /api/evidence/laps` uses the same pagination and season/category/class,
rider/event/session filters. `coverage_laps` includes finished-session laps;
`coverage_sectors` requires all four non-null sector fields; `timing_laps`
returns unfiltered lap input, including pit and missing-timing rows, for consumers
to apply their own chart-specific timing rules. These records are not a claim that
every row contributes to an arbitrary filtered timing statistic.
`GET /api/evidence/standings` provides the rows counted by standings coverage
with source URLs and the stored legacy `is_final` flag, which is not proof of
reviewed season finality. It accepts season/category/class/rider and pagination.

`GET /api/sessions/{session_id}/timing-evidence` returns paginated exact
session-scoped contributors. `paddock_timed_laps` uses Paddock's valid-time,
optional pit exclusion and per-rider 115%-median inclusive filter;
`paddock_sector_best` returns each rider's tied best sector records, and
`paddock_sector_benchmark` returns tied all-rider session bests. Optional
`sector=1..4` narrows sector metrics, and `contributing_sectors` identifies each
record's winning sectors. `riders` is a comma-separated ID selection, with an
empty value selecting none; benchmark metrics always use all riders.
`classic_clean_laps` instead applies Classic's non-pit, session-wide median and
strictly-less-than-115% rule. Timing records are not interpolated. The full
session is read before filtering and pagination so medians and bests remain
faithful even when only some riders or one page are requested.
`classic_sector_best` and `classic_sector_benchmark` return the tied minima of
Classic's sector heatmap; `classic_sector_distribution` returns its non-null
sector samples and requires `sector`. Classic groups by display name, so records
disclose `name_group_rider_ids`; a selected name collision must include every ID
in that session or the request is rejected. This is not a rider identity merge.
Non-finite parsed values retain their original text and are identified in
`sector_nonfinite` rather than emitted as invalid JSON numbers. Evidence is
session-scoped: multi-session name collisions require separate validation.

Paddock's included-lap counts and chart-point sample actions open these exact
timing contributors under the current rider/pit/slow scope. Sector values and
theoretical sums expose all tied source laps, while benchmark actions include
unselected riders explicitly. Changing the report scope closes stale evidence
without remounting comparison controls; Back/Forward and source return restore
the local cohort/page. Newly opened records receive keyboard focus; closing
timing, race or Q2 records returns focus to the opening control if it is still
present. History restoration does not move focus to a stale control.

Available rider-season Q2 pole and coverage cells open event/class-grouped Q2
evidence. Duplicate coherent source classifications remain inspectable but
count once; invalid rows are labeled and conflicting groups are excluded.
Exact Q2 session links preserve rider highlighting. Missing qualifying coverage
never becomes zero, and this proxy is not an official or penalty-adjusted grid.

Career profiles use a reusable identity card with individually reviewed
biography facts where collected. Face portraits are omitted for every rider,
including riders with approved photos; there are no initials tiles, placeholder
rectangles or reserved photo columns. Biography/circuit sources and statistical
methods are collected in **Sources, credits & data notes** at the bottom of the
page. Current-layout labels stay with circuit visuals. The shared portrait API
and approved assets remain available to other consumers, but React does not
request them. Unapproved official image references and the full local biography
catalog are not shipped.
Approved number designs replace plain numbers in profile titles, featured
championship identities and race podiums; they are not a separate artwork gallery.
A rider identity uses the latest verified design for its stable rider ID,
independent of the selected year/class or a missing/different classification
number, with its actual design year/class/number credited below. Multiple designs
in the latest year are selected deterministically. Missing or failed designs retain the plain
number (or initials when the race number is unknown).
The additive `/api/riders/{rider_id}/number-identity` metadata and `/image`
endpoint use the shared verified identity selector. Existing season-scoped
`number-art` endpoints retain their original contract; portrait matching is unchanged.
Classic uses the same verified artwork beside Home championship rider-card
headings and every rider-named profile chart or comparison-counter title,
including both riders in head-to-head comparisons. Plain headings remain when artwork or an unambiguous
results rider ID is unavailable. Source/design references, including gallery sources, are collected once per
displayed design in a footer at the bottom of the page. Profile portrait gating
and the scoped artwork gallery are unchanged.

The other views cover category-scoped championships, session results, rider lap
comparisons, and sector analysis. Explicit season/event/session deep links retain
their destination rather than being redirected to the new entry page.
Session pages also show a compact circuit outline when the sourced catalog
recognizes the venue. These are explicitly **2026 reference layouts**, not
reconstructions of historical tracks or sector maps; facts and OpenStreetMap
attribution remain linked. Uncollected venues retain normal analysis without
invented geometry.
Race and Sprint results lead with recorded podium positions and a directly
labeled **elapsed-time difference to P1 (s)** graphic. The comparison uses
validated positive elapsed durations for same-lap classified finishers with a
unique P1, never parsed lap/penalty gap text or a recalculated race order.
Conflicting source gap labels, non-finishers and missing timings remain
explicitly unscaled. These are elapsed-time differences, not official adjusted
winning margins; original times, gaps, statuses and source labels stay accessible.
Practice and qualifying use session-classification language without race podiums.

On mobile, championship headlines stay with the main graphic and recovery
bridges precede standings. Long classifications, standings, career records and
comparison controls have explicit Show/Hide disclosures (open initially on
desktop). Collapsing them does not unmount searches or filter selections.
Source/timing qualifications stay accessible in the bottom notes, including
when detail tables and advanced controls are collapsed. Primary statistics and
chart labels omit provenance qualifiers such as "recorded" and "imported";
final/to-date distinctions, units and unavailable values remain explicit. Narrow
charts reduce axis-label density without removing data; hover/tap retains full
labels. Chart zoom/pan, wheel/pinch zoom and double-click zoom are disabled on all
devices; chart hover/tap and normal browser scrolling/accessibility zoom remain available.

Every season has an evidence-backed story: dominance,
consistency, narrow margins or a turnaround, with the actual supporting metric.
The 2026 championship highlights Marc Marquez's recovery from the verified
102-point deficit, including every imported Sprint and Grand Prix. His 2025
story combines the recorded dominance with a clearly attributed MotoGP article
for the injury-recovery context; injury history is not inferred from race data.
Stories are generated deterministically from stored results, with no AI API calls.
Standings-only headlines name the first-ranked rider and show the exact points
margin to the second-ranked rider, or the points total when no second rider is
available. Only reviewed final official standings use championship-winning
language. Official snapshots and imported totals retain their own source wording;
they do not imply dominance or a comeback without supporting race evidence.

Every available season/category overview includes two evidence-backed charts.
Layouts adapt to the story rather than using a separate bespoke template for
each season: comeback curves and floating-bar recovery bridges, decisive-session
bars, wins-versus-points scatter plots and stacked podiums, victory doughnuts,
or close-finish rank comparisons and gap lollipops. Snapshot-only seasons use
official-score bars and classified-point shares without inventing a timeline.
Missing standings instead show actual stored-record and session coverage counts.
Win shares use recorded wins as their denominator; point shares describe the
classified standings table, not all points awarded in races. All profiles retain
the underlying standings, source caveats and responsive light/dark styling.

The preview supports dark/light themes and shareable season/event/session URLs.
It is English-only; Classic retains the full analysis suite and EN/ES/IT support.
Coverage is reported from imported results, not assumed complete. Scoring
weekends and GP race results are counted separately: a cancelled GP can still
have a completed Sprint. Restarted race classifications remain on the timeline,
but sessions awarding no points do not add a phantom GP win or countback finish.
Lap-only sessions remain available even when the
official classification is empty. Historical comparisons are not called
"all-time" until the database genuinely covers the earlier premier-class era.
For 1949–1989, official final `championship_standings` preserve stored ranks and
decimal points, including dropped-score and half-point rules. Partial historical
race classifications are not used to reconstruct title progression, GP-win totals
or podium totals. A tied points total does not override the official rank.
Missing usable standings produce an honest incomplete-story state, not invented
zero-point leaders. Bottom notes describe newer seasons as imported results;
the app does not certify their completeness or any unrecorded points adjustments.

The database does not currently preserve PDF lap/sector cancellation annotations
or new-versus-used tyre flags. Raw timing comparisons may include cancelled
times; they do not certify official valid-lap rankings or infer tyre age.
These limitations require a separate importer/schema enhancement.

### Run the preview locally

Requires Node.js 22.12+ and the existing ODBC Driver 18 / Azure CLI SQL setup
described below. SQL credentials are never included in the frontend.

```powershell
python -m pip install -r requirements-dev.txt
az login
Set-Location .\preview-web
npm ci
npm run build
Set-Location ..
python -m uvicorn preview_api:app --host 127.0.0.1 --port 8502
```

Open `http://127.0.0.1:8502/paddock/` (the revision-root URL also works). For
frontend hot reload, run `npm run dev` from `preview-web` in another terminal;
Vite proxies both `/api` and `/paddock/api` to port 8502.

```powershell
python -m unittest test_preview_api test_sql_connection test_motogp_results
Set-Location .\preview-web
npm test
npm run lint
npm run build
```

### Deploy side by side in the same Container App

Run `.\scripts\deploy-preview.ps1` from the repository root. It builds
`Dockerfile.preview` in the existing ACR, enables multiple revisions, pins 100%
of main-domain traffic to the existing classic revision **before** creating the
preview revision, and assigns the stable `classic` and `preview` labels. It
refuses an ambiguous production traffic split. Both engines use ingress port
8501; the revision label chooses the engine, not a query parameter or header.
No new app, database, registry, or environment is created.

### Route the custom domain by URL

`infra/paddock-route.json` uses the existing environment's native HTTP routing:
the path-segment prefix `/paddock` targets the `preview` label, and all other
paths target `classic`. `/paddock-other` does not match Paddock. No path rewrite
is required: React assets, navigation and API requests work under `/paddock/`,
and `/paddock` redirects there while preserving the query string.

After deploying and verifying the prefixed preview, run:

```powershell
.\scripts\deploy-paddock-routing.ps1
# Inspect the printed route-host URL before the hostname cutover:
.\scripts\deploy-paddock-routing.ps1 -BindDomains
```

The first command validates the route host without changing custom-domain
bindings. The second snapshots the two existing app hostname/certificate
bindings in ignored `.azure\paddock-domain-bindings.json`, removes those bindings
from the app, and binds the same certificates to the route. It checks Classic,
React and a SQL-backed story on both domains, and restores the original app
bindings if cutover fails. Certificates are never deleted or reissued.
Keep the snapshot for rollback; the script refuses to overwrite it.

TLS bindings select a hostname, not a URL path. These are environment-scoped
certificates, so the route can reuse them. The existing default Consumption
ingress is used: no Front Door, Application Gateway or premium ingress is added.
Build/storage usage and traffic-driven compute, requests, bandwidth and logs
can still affect the bill; this is not a guarantee of zero incremental cost.

`infra/main.bicep` validates the same route rules. Its `customDomains` parameter
is deliberately required: supply `[]` only before hostname migration, or the
actual existing bindings afterward. Never apply an empty domain list to an
already-bound route. The deployment script preserves the live bindings.

The script prints the label URL after checking revision health and the unchanged
production traffic allocation. A prebuilt image can be deployed with
`.\scripts\deploy-preview.ps1 -Tag <existing-tag> -SkipBuild`.
The existing `redeploy-app.ps1` now moves the `classic` label and named production
traffic together when releasing future Streamlit updates, preserving preview
isolation. Do not reset ingress to `latest=100` or switch back to single revision
mode while both engines are in use. Multiple active revisions can incur
additional compute charges.

For a preview-image rollback, move the `preview` label back to a known-good
**passwordless, `/paddock`-compatible** revision; main-domain traffic does not
need to change. Before removing Paddock entirely, remove its route rule and
restore root routing/custom-domain bindings as appropriate, then remove its label
and deactivate its revision without touching Classic. Never roll back to an old
password-based image or leave a live route targeting a removed label.

## Reviewed 2016 Moto2 championship scoring

Championship queries use `dbo.vw_championship_classifications`, a scoring-only
overlay over the existing effective classifications. Apply
`migrations/20261130_01_championship_scoring.sql` before deploying these queries.
Existing databases need the historical/effective-view migrations first, followed
by `20261130_01_championship_scoring.sql`, then the reviewed repair and endpoint
verification. An old app can keep running against the additive schema. Without
the new view, updated Paddock championship requests fail explicitly with HTTP
503 and Classic stops with a query error; neither falls back to incorrect scores.
Do not promote the updated app before the view and reviews are verified.
The raw classifications, race participation, starters, finishers, laps, timings,
official standings and the general effective view are unchanged.

The [official Valencia championship matrix](https://resources.motogp.com/files/results/2016/VAL/Moto2/RAC/worldstanding.pdf)
records only the restarted Mugello race's points. The abandoned three-lap
PART 1 retains its original positions and provisional API points as `raw_points`,
but contributes zero championship points. Reviewed Qatar/Baldassarri and
Brno/Luthi withdrawals contribute explicit DNS zeroes only in the scoring view,
not synthetic race classifications. All other absent or unknown scores remain
unknown. A subsequently imported authoritative classification supersedes a
reviewed non-start.

`repair_2016_moto2.py` fetches official API records, race-day grids, classifications
and every round's championship PDF. It compares all 144 top-eight GP endpoints
with both round snapshots and the final per-GP matrix before applying 33 reviews
in one transaction. Reviews retain source URLs, SHA-256 fingerprints, original
API entries, raw database snapshots and the verified endpoints. Reruns reject
changed evidence or conflicting database records rather than silently replacing
reviews. No app deployment is performed.

```powershell
python repair_2016_moto2.py --output review-audit.json
python repair_2016_moto2.py --output review-audit.json --apply
# Explicitly use the installed older driver when ODBC 18 is unavailable:
python repair_2016_moto2.py --output review-audit.json --apply --odbc-driver "ODBC Driver 17 for SQL Server"
```

Keep audit output outside the repository. Existing championship response shapes
remain compatible; source evidence adds `source_url`, `raw_points` and
`review_kind`, with `source_kind=official-reviewed` for reviewed scoring inputs.

### Cross-season scoring repairs

`repair_championship_scores.py` reviews the eleven season/class combinations
identified by the complete-score audit. It uses the official standings API for
exact rider IDs/ranks, and the final championship PDF for each GP's score,
including fractional points. Matrix columns must match the imported calendar;
the cancelled Qatar column in 2020 MotoGP is accepted only with zero scores.
Earlier split-race parts also require an official classification PDF identifying
PART 1. Corrections cover every ranked rider with a published matrix in those
affected classes, not just the top eight.

The additive `20261130_02_reviewed_race_scores.sql` migration enables
`review_kind=corrected-score` in the existing championship-only overlay. Raw race
positions, statuses, participation, timings, external supplements and official
standings are not rewritten. Existing classification scores can be corrected
to the source's numeric value; absent classifications remain absent. The repair
reports missing records and zero-total riders omitted by the PDF separately
rather than inventing a race-by-race matrix or DNS.

```powershell
python repair_championship_scores.py --output cross-season-audit.json
python repair_championship_scores.py --output cross-season-audit.json --apply --odbc-driver "ODBC Driver 17 for SQL Server"
```

Run the earlier championship-scoring migration first. Applying the repair
executes the second migration, persists reviewed original inputs and source
fingerprints, verifies each available GP sum, and commits atomically. A
conflicting prior review or changed input aborts the transaction. Apps already
reading `vw_championship_classifications` use these repairs without an image
deployment; general result views remain unchanged.

## Data sources

| Source | URL | Purpose |
|--------|-----|---------|
| **MotoGP PulseLive API** | `api.motogp.pulselive.com` | Session metadata, classifications |
| **MotoGP Resources** | `resources.motogp.com` | Official timing PDFs (lap & sector analysis) |

Both are free and **require no API key or authentication**.

## What You Get

A multi-sheet Excel workbook with **two sheets per session** (e.g., FP1 Results + FP1 Laps):

**Results sheets** — classification summary:
- Position, rider, team, bike, total laps, time, gap, best lap, top speed, points

**Laps sheets** — full lap-by-lap timing data:
- Every lap for every rider: lap time, T1, T2, T3, T4 sector splits, speed
- Tyre compounds (front/rear), pit stops, run/stint number
- Best lap per rider highlighted in bold purple

Rider timing blocks are preserved across PDF columns and pages. Pit and out
laps are included; speed cells are left blank when the source does not record it.

Sessions covered: **FP1, Practice, FP2, Q1, Q2, Sprint Race, Warm Up, Race**

## Setup on Windows

### Prerequisites

- **Python 3.10+** — Download from [python.org](https://www.python.org/downloads/) or install via `winget`:
  ```powershell
  winget install Python.Python.3.12
  ```
  > During installation, make sure to check **"Add Python to PATH"**.

### Install Dependencies

```powershell
pip install requests openpyxl pdfplumber
```

| Package | Purpose |
|---------|---------|
| `requests` | HTTP client for API calls and PDF downloads |
| `openpyxl` | Excel (.xlsx) file generation |
| `pdfplumber` | Parsing official timing PDFs for lap/sector data |

### Verify Installation

```powershell
python --version          # Should show 3.10 or higher
pip show requests openpyxl pdfplumber
```

## Usage

### Basic — Get the Full Latest MotoGP Weekend

```powershell
python Get-MotoGPResults.py
```

This downloads data for **all sessions** (FP1 through Race) of the most recent finished MotoGP Grand Prix.
The downloader verifies that the selected category's main race is finished;
events marked finished by the API without a completed race are skipped.

### Options

| Flag | Description | Default |
|------|-------------|---------|
| `--year YYYY` | Season year | Current season |
| `--category NAME` | `MotoGP`, `Moto2`, or `Moto3` | `MotoGP` |
| `--output FILE` / `-o FILE` | Custom output file path | Auto-generated |

### Examples

```powershell
# Full weekend data for the latest MotoGP race (default)
python Get-MotoGPResults.py

# Latest Moto2 weekend
python Get-MotoGPResults.py --category Moto2

# A specific past season
python Get-MotoGPResults.py --year 2025

# Custom output file name
python Get-MotoGPResults.py --output "C:\Users\me\Desktop\austin_full.xlsx"
```

### Output

The script shows progress as it processes each session:

```
MotoGP Full Weekend Data Downloader
Sources: api.motogp.pulselive.com + resources.motogp.com (free, no API key)

Finding season (current)...
   Season 2026
Finding latest race event...
   Red Bull Grand Prix of The United States (2026-03-29)
   Circuit Of The Americas, Austin
   Category: MotoGP™
Fetching all sessions...
   8 finished sessions found
        FP1  Free Practice 1           2026-03-27T10:45
         PR  Practice                  2026-03-27T15:00
        FP2  Free Practice 2           2026-03-28T10:10
         Q1  Qualifying 1              2026-03-28T10:50
         Q2  Qualifying 2              2026-03-28T11:15
        SPR  Sprint Race               2026-03-28T15:00
        WUP  Warm Up                   2026-03-29T10:40
        RAC  Race                      2026-03-29T15:00

--- Race (RAC) ---
   Downloading classification...
   21 riders classified
   Downloading analysis PDF...
   Parsing lap-by-lap data (233,433 bytes)...
   20 riders, 322 lap entries extracted

Saved to: MotoGP_2026_USA_motogp_full.xlsx
   16 sheets | 1266 total lap entries
```

The auto-generated file name follows the pattern: `MotoGP_{year}_{event}_{category}_full.xlsx`

### Excel Sheets Structure

| Sheet | Contents |
|-------|----------|
| `FP1 Results` | Free Practice 1 classification |
| `FP1 Laps` | FP1 lap-by-lap times + T1/T2/T3/T4 sectors |
| `PR Results` | Practice classification |
| `PR Laps` | Practice lap-by-lap times + sectors |
| `FP2 Results` | Free Practice 2 classification |
| `FP2 Laps` | FP2 lap-by-lap times + sectors |
| `Q1 Results` | Qualifying 1 classification |
| `Q1 Laps` | Q1 lap-by-lap times + sectors |
| `Q2 Results` | Qualifying 2 classification |
| `Q2 Laps` | Q2 lap-by-lap times + sectors |
| `SPR Results` | Sprint Race classification (with points) |
| `SPR Laps` | Sprint Race lap-by-lap times + sectors |
| `WUP Results` | Warm Up classification |
| `WUP Laps` | Warm Up lap-by-lap times + sectors |
| `RAC Results` | Main Race classification (with points) |
| `RAC Laps` | Main Race lap-by-lap times + sectors |

## Web Dashboard

The Streamlit dashboard reads imported results from Azure SQL; it does not read
the generated Excel workbooks. Use `load_to_sql.py` to update the database.
If a session's API classification is empty, the loader resolves PDF lap riders
from classifications in other sessions of the same GP and category. It reports
this source gap and does not fabricate classification results.
Events without any finished sessions in the requested category are not inserted,
even if the API incorrectly labels the event finished. A GP can have a completed
Sprint but a cancelled main race, so GP coverage and main-race counts can differ.

```powershell
pip install -r requirements.txt
az login
# The signed-in Entra account must have database access; see authentication below.
streamlit run dashboard.py
```

Navigation groups all existing analyses into **Overview**, **Race Centre**,
**Riders**, **Season**, and **History**. Overview opens with the latest loaded
season's MotoGP World Championship: leading riders, points gaps, standings,
and title-race progression, with a link to the detailed championship analysis.
The GP and date of the latest imported result are shown explicitly; missing GPs
can affect standings. **Data coverage** retains the historical
database statistics and coverage charts. Navigation and filters are preserved
when switching between English, Spanish, and Italian.
Explicit timing links initially select every requested rider with eligible
samples, rather than applying the native top-five/eight/three defaults. Manual
subsets and empty selections remain intact on rerun and report return; unlinked
reports retain their existing defaults and Speed Trap's empty-means-all behavior.

Classic labels an official standings table **final** only when the shared
reviewed final-import confirmation matches its exact season, source class and
displayed raw standings snapshot. Missing, stale or unreviewed confirmation,
including mixed source-class labels, leaves **finality unconfirmed**; neither
calendar years nor legacy `is_final` flags establish this label. Championship
finality does not establish complete race or timing archives. Reviewed import
confirmation updates these localized labels without yearly frontend edits.
Championship links with an actual class retain that class in both race-point
inputs and official standings, including historical class names. Links without
an actual class retain the existing family-wide view.

The default light theme is configured in `.streamlit/config.toml` and included
in the Docker image. Switch light/dark appearance through Streamlit's top-right
**menu > Light / Dark**; localized sidebar guidance points to this control.
The native control themes widgets, tables, charts, and custom cards without a
server restart, preserving filters and language. The preference is browser-local,
not a process-global setting. Custom light/dark variants require Streamlit 1.51
or newer, as specified in `requirements.txt`. Streamlit has no supported Python theme setter,
so the dashboard uses its native control rather than a simulated sidebar toggle.
Plotly uses Streamlit's theme-aware template, including animation axes and labels;
explicit podium and in-bar label color pairs retain their readable contrast.
The visual refresh retains the database schema and existing
analytical views. Both championship views share the same Race + Sprint points
calculation. Both views show tied points as shared positions, without
claiming to apply official championship countback rules.
For imported seasons before 1990, both championship views instead use the
official final positions and decimal points, preserving the period's counting
rules. They do not reconstruct a cumulative progression from missing race points.

Dashboard interaction tests use sample data and never connect to Azure SQL:

The first two coverage charts include localized explanations below each chart.
GP counts describe imported weekends, not a complete historical calendar.
Lap/sector counts describe imported timing records and source availability,
not laps actually raced; the sector indicator records T1 availability, not
necessarily a complete four-sector lap.

Sector Heatmap requires all four sectors before showing an ideal lap or its
gap to the best lap. Missing sectors leave those values unavailable.

Race/Sprint cumulative gaps use unfiltered lap timing, including slow and pit
laps. Missing or invalid timing invalidates subsequent elapsed totals; gaps
are shown only where every selected rider has complete timing. Position Battle
is a reconstruction, not official live timing: each lap requires complete times
for every rider whose classification reports reaching that lap. Missing data is
not replaced with final finishing positions, and Q2 is not treated as a grid.

Category selection uses the shared allowlist in `category_scope.py`: premier
(MotoGP/500cc), intermediate (Moto2/250cc), lightweight (Moto3/125cc), and separate
350cc, 50cc and 80cc championships. Source labels are
preserved; predicates ignore the trademark suffix, surrounding spaces and case.
These were independent world championships, not a universal feeder ladder.
Points and standings must never be summed across categories.

Classic filters belong to the active task and are remembered independently:
race analysis selects season, GP, available category, then session; championship
views require a season and a single category, defaulting to premier class.
**Riders > Pilot Profile** starts with every imported category and season for
the selected rider, regardless of the category used on another page. Narrow the
career using its category multiselect and **Season > All** or a particular year.
Points and season statistics remain separated by actual class, including riders
who contested several classes during the same year. Head-to-head comparisons
match the same session, not unrelated classes at the same GP.
Season tables include **Q2 poles** and the rider's classified Q2 event coverage,
using finished MotoGP Q2 from 2013 and Moto2/Moto3 Q2 from 2019. Missing or
unsupported qualifying stays blank, not zero. The method caption explains
that these imported Q2 wins are not complete historical or penalty-adjusted
starting-grid pole totals. The Paddock career API exposes the same nullable
counts without adding qualifying to race or title totals.
Coverage, circuit history and cross-year views allow several category families
for a labeled comparison of imported race/session coverage. The detailed
analytics underneath are for the selected **Detailed analysis category**;
they never silently pool championships or point totals. Empty selections show
an explicit prompt. Navigation and language changes retain each task's filters.
Race comparison controls have tracked widget keys, including the Lap Times
rider selection (also an explicitly empty list), rhythm depth and distribution
chart style. Return navigation restores them after the analysis-scope reset;
chart styles use language-independent values.
Classic provides internal drill-down actions from Home rider cards to the
stable-ID rider profile, from a Race Centre event to its physical circuit, and
from profile season records to the matching championship class/year.
**Back to previous report** restores the source report's saved filters and
entity selections without changing language or browser theme. This initial
slice uses native buttons. Classic also accepts validated deep links using
`view=riders|championship|results|laps|sectors`, family `category`, `season`,
and exact UUID `rider`, `event`, `session`, `highlight` and comma-separated
`riders` parameters. Race reports require an exact session; repeated parameters,
source-context conflicts and unavailable profile/season scopes are rejected.
Restarted sessions with identical labels are disambiguated by their IDs.
Missing session labels use the exact session UUID, never an inferred race label.
An empty `riders=` explicitly selects no timing records. Classic retains its
fixed pit/slow-lap exclusion methodology and rejects links requesting those
exclusions be disabled. A supplied Paddock theme is explicitly not applied to
Classic's browser-local theme. `view=circuits` requires the exact catalog-derived
`circuit` key (including normalized name/place keys for uncatalogued venues).
Optional `class` uses an actual canonical class, never a family label, and must
match the source session or season. Circuit links restrict event IDs to the
requested season before loading report records, and never fall back to another
physical circuit if the requested key becomes unavailable.
`lang=en|es|it` is applied before the language control initializes.
Profile finishing-position chart selections expose the exact scoped source row
and an explicit classification action; the adjacent record selector provides
the same action without chart interaction. GP labels never resolve identities.
Native return navigation restores saved filters, not browser scroll position.
The profile's **Contributing source records** panel reproduces its existing GP
wins/podium/appearance and Sprint win/appearance cohorts from the currently
filtered career rows, without Paddock's scoring/finished-session guard.
It preserves actual class, nullable points, source kind and exact entity IDs;
podiums include wins. Each selected contributor can open its exact classification,
the corresponding year/class circuit scope, or a contextual Paddock race link.
These native records do not depend on the provisional HTTP evidence endpoints.
Circuit winner bars likewise expose their current name-group classifications,
with a keyboard equivalent and wins/podium contributor selectors. Multiple
rider IDs within an existing display-name group remain visible; selecting a
single source row, not a rider-name lookup, determines the race action.
These are real contributing classification rows for the current circuit scope,
not timing/qualifying inputs or a new finished-session/scoring methodology.
Grid Advantage's percentage tile and top-Y bars expose their exact qualifying-proxy
denominator/numerator race classifications, with a keyboard threshold selector
and exact session/rider actions. Unclassified starters and nullable points remain
visible in the denominator. Derived Q1/Q2 positions are not actual starting grids;
the panel's source kind describes race classifications, not qualifying inputs.
Grid comparison controls and the selected source row survive native return navigation.
Frequency/conversion heatmaps and the cross-season trend retain their existing
calculations; they do not yet have chart-selection contributor actions.
Reliability's stacked outcome bars and keyboard group/outcome selectors expose
their exact RAC classification rows, including DNS, cancelled sessions, unknown
statuses and nullable points under the unchanged report rules. Name-group IDs
are disclosed before exact-row navigation. The finish-rate denominator includes
Other; the stacked chart excludes it. Contributor outcome counts must match the
displayed aggregate or source actions are blocked, without changing the charts.
Profile, Circuit, Grid and Reliability contributor tables and exact-row selectors
use 50-record pages while their counts and percentages retain the complete cohort.
Native source returns restore the selected page, filters and exact row, with the
contributor panel expanded. Changing a contributor cohort resets its page; selecting
a profile finishing-position marker opens that record's page, while subsequent
manual page browsing remains available.
Tables reachable from these multi-category views identify the actual racing
class, including the circuit winners table and season/coverage summaries.
Season-based labels use **500cc** through 2001 and **MotoGP** from 2002,
**250cc** through 2009 and **Moto2** from 2010, and **125cc** through 2011 and
**Moto3** from 2012, never combined family names. Cross-year rider/team summary
tables and country coverage totals split records by actual class rather than
attaching a single class label to a combined historical total. Existing
multi-class profile, champion and constructor-era tables retain their class
columns; the category selectors continue to use family names for navigation.

**History > Circuits** matches physical circuit names and verified aliases,
not reused GP short codes. Track facts do not change with the racing class;
the winner, timing and points analyses below remain class-scoped. The bundled
`circuit_catalog.json` contains sourced modern-layout length and corner counts
for Jerez, Le Mans (Bugatti), Assen, Mugello, Phillip Island and Valencia,
verified on 2026-11-27 against the active track entries in the
[official MotoGP event API](https://api.pulselive.motogp.com/motogp/v1/events?seasonYear=2026).
Official circuit/track IDs preserve the factual snapshot's provenance.
Modern diagrams and distances must not be interpreted as the layout used
in every historical season.
The six bundled outlines are also shown beneath the selected event header
throughout **Race Centre**, including a single GP's all-session view, and in
expandable circuit panels in **History > Cross-Year > Circuit Pace Evolution**.
All-GP aggregates do not display a misleading single-track outline. Each
diagram retains its geometry source and license attribution; unmatched circuits
omit the outline, its captions and any otherwise empty outline panel.

Attendance means an explicitly reported MotoGP record, with year, weekend or
race-day scope and source. The initial verified record is Le Mans:
[311,797 over the 2025 GP weekend](https://www.motorsport.com/motogp/news/french-gp-breaks-moto-gp-attendance-record-in-2025/10721868/).
Capacity, ordinary attendance and unverified or disputed historical estimates
are not substituted. Missing circuit facts, attendance records and reusable
geometry are omitted without placeholder messages; this is a curated snapshot,
not a live all-time ranking. Race-result and timing coverage messages remain
independent.

Diagrams are original Plotly renderings of mapped raceway coordinates, with
local longitude/latitude projection and equal axis scales. Geometry is
[OpenStreetMap contributors' data](https://www.openstreetmap.org/copyright),
not copied MotoGP artwork. The bundled circuit database is available under
[ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/); each outline records
its OSM source identifiers and retrieval date. Attribution and source links
appear beneath the diagram. No runtime map API or external artwork request
is required.

Pilot Rhythm and Sector Heatmap compare absolute times within one selected
session, not across unrelated circuits or conditions. Pace cleaning excludes
pit laps, non-finite/non-positive times, and laps at least 15% slower than their
own session's median. Lap loaders preserve stable session/event IDs and context;
combining sessions no longer changes their outlier baselines. Speed Trap keeps
its all-session/event/season aggregation.

```powershell
python -m unittest test_dashboard test_motogp_results
```

## Official Grand Prix Archive

### Archive analytics contracts

The expanded-history views are available in Classic:

- **Riders → Pilot Profile** starts with a class-lane career timeline. Circles
  combine recorded race participation with independently stored official final
  standings; stars indicate official world titles. Standings-only seasons are
  retained, and linked sources remain available. Race-result detail selects one
  season rather than overlaying every career season.
- **History → Cross-Year → Champions by year and class** shows official final
  rank-one records only, with an adjustable era, actual classes, joint winners,
  source links and a years-as-rows option for narrow screens.
  Empty cells mean no stored official champion, not that no
  championship took place; provisional standings never establish titles.
- **History → Cross-Year → Constructor eras** shows imported race-winner shares
  by actual class and decade. Unknown constructors remain in the denominator,
  and grouping smaller constructors preserves every recorded victory. These
  shares are not official constructor titles or guaranteed full-calendar totals.
- **Overview → Data coverage → Data Quality & Coverage** contains the archive
  availability heatmap only. Select standings, race classifications, laps or
  complete four-sector rows. Independent source aggregates prevent join
  multiplication; finished imported sessions seed otherwise empty cells and
  missing calendar years stay visible. Standings include final/current rows;
  timing counts cover all finished session types. Availability is not completeness.

Historical constructors come from the classification when available, falling
back to the team record, never the other way round. Unknown teams do not remove
known historical constructors from the charts.

Points efficiency is a **nominal recorded-entry metric**, not championship
efficiency over the scheduled calendar. It uses 25 per recorded race entry
from 1993 and 12 per recorded Sprint entry from 2023, including recorded DNS
entries. Earlier scoring systems, missing scores and totals outside these
bounds remain unavailable rather than becoming zero. Shortened-race maxima
are not inferred. Official full-season points are never divided by partial
imported start counts. Only official final rank-one standings establish titles.
See the [scoring-system history](https://www.boxrepsol.com/en/motogp-en/motogp-scoring-system-history-and-evolution/).

Grid analytics use an explicitly labeled **qualifying-order proxy**, not an
official starting grid: Q2 followed by non-promoted Q1 riders. Supported
two-stage formats are MotoGP from 2013 (12 in Q2, two promoted) and Moto2/Moto3
from 2019 (18 in Q2, four promoted). Both complete stages and a matching order
for every recorded starter are required. DNS entries are excluded; DNF and
unclassified starters remain in finish-conversion denominators. Position gains
use classified finishes only. Grid penalties, older formats and incomplete
orders are not guessed. See the [2013 format](https://www.crash.net/motogp/news/189421/1/motogps-2013-qualifying-format-explained)
and [official 2019 qualifying archive](https://www.motogp.com/en/videopass/archive/season-2019/malaysia).
Pole statistics count recorded Q2 winners only within these supported formats;
missing qualifying records are unavailable, not zero historical career poles.

Circuit pace uses the race winner's recorded non-pit laps and classification
best lap, keyed to physical circuit names/curated aliases rather than GP short
codes. Separate observations do not imply unchanged layouts or conditions.
Cancellation flags are not yet stored, so these are recorded times, not
certified valid-lap rankings. This diagnostic is presented only on the data
quality dashboard; analytical charts retain ordinary methodology captions.

### Importing the archive

`import_historical.py` imports official race classifications and independent
standings in bounded season/class transactions, separately from full-weekend
practice/qualifying ingestion. It supports 500cc (1949–2001), MotoGP (2002–),
250cc (1949–2009), Moto2 (2010–), 125cc (1949–2011), Moto3 (2012–), 350cc
(1949–1982), 50cc (1962–1983) and 80cc (1984–1989).
Install `requirements.txt` and sign
in with an Entra account authorized to write to the database.

```powershell
# Phase 1: fetch and validate the pilot, without writing to SQL
python import_historical.py --years 1966,1975

# Explicit additive migration, followed by atomic per-season imports
python import_historical.py --years 1966,1975 --apply --migrate

# Expand only after verifying the pilot
python import_historical.py --years 1976-1989 --apply
python import_historical.py --years 1960-1974 --apply
python import_historical.py --years 1949-1959 --apply

# Lower-class pilots and modern race/PDF imports
python import_historical.py --years 1969 --category 50cc --apply
python import_historical.py --years 1969 --category 350cc --apply
python import_historical.py --years 1984 --category 80cc --apply
python import_historical.py --years 2026 --category Moto2 --apply --include-laps
python import_historical.py --years 2026 --category Moto3 --apply --include-laps
```

Apply the checked-in migration before running the updated normal SQL loader
or dashboard against an existing database; migrations add classification
constructors, session-specific rider numbers, archive/provenance tables and the
effective classification view. They do
not rewrite existing timings, classifications, or laps. Azure SQL authentication
remains passwordless; the deployed app needs only its existing read permissions.

The importer preserves:

- Available race classifications and constructors even when no team is recorded.
- **Official final championship standings** in `championship_standings`,
  including fractional points and source-provided ranking, rather than applying
  today's scoring rules to historical results.
- Current-season standings remain explicitly non-final. Where the official API
  supplies race results but no standings, a source-gap marker is retained and
  no official final ranking is invented.
- A JSON source snapshot, SHA-256 fingerprint and verified row counts in
  `historical_imports`. Original existing rider profiles are not overwritten.
- Existing shared weekend metadata is reused unchanged when adding another
  class. Reusing an event ID for a different season stops the transaction.

**Coverage is not completeness.** The API sometimes labels a historical race
`FINISHED` but returns an empty classification. Those sessions remain empty:
no winner, zero score, or lap timing is invented. Some weekends do not list
the selected class at all; the snapshot records that source limitation without
asserting that its race never took place. Zero placeholders for unavailable historical
race points, lap counts and top speeds become SQL `NULL`. Official final
standings are stored separately and must not be derived by summing those gaps.
Later 125cc/250cc race tables that contain a winner but no nonzero score also
have unavailable points, not zero-point wins. Their raw snapshots stay unchanged;
cached reruns upgrade only zero placeholders within the verified transaction.
Scored race tables retain genuine zero scores, including unawarded modern
Moto2/Moto3 race parts.
The pilots, for example, provide Agostini's official 36 points in 1966 and
84 in 1975, but only part of each season's race classifications.

Source fidelity does not guarantee that every supplied point total is reliable.
Data-quality warnings appear only in Classic **Home > Data coverage**, under
**Data Quality & Coverage**, not on analytical pages in either app.
This section lists unsupported source categories and category-scoped official
final score anomalies, including the affected seasons, raw ranks/scores and sources.
Analytical views have no diagnostic banners or verification-required labels.
Historical counted/gross scoring or source discrepancies may explain a mismatch;
the original ranks and raw scores are preserved for verification, while derived
gaps, title margins and point-progression claims are withheld. For example, the
1970 350cc API supplies 9/28/46 points for its first three ranked riders. These
values are not silently corrected or replaced with reconstructed race totals.
Paddock retains its safe source-score/rank chart pair; inconsistency flags remain
in the API for diagnostics. Missing-data prompts, operational errors, source
attribution and ordinary chart methodology remain visible.

Source snapshots are cached in ignored `historical_cache\`. Cached reruns verify
the stored rows without duplicating them; `--refresh` refetches official data.
Each season commits only after comparison with its source. If verification fails,
that season rolls back and the command stops; earlier committed seasons remain.
Unexpected existing rows are not silently deleted to force a match.
Successful HTTP responses are also cached for interrupted fetches. Uncached
requests are spaced two seconds apart. HTTP 429 stops the import without caching
an error as empty data; honor `Retry-After` when supplied and allow a cooldown
before resuming. Do not bypass source access restrictions or run parallel
uncached archive fetches.

### Audited external supplementation

`import_external.py` pins the public Kaggle dataset to a reviewed SHA-256 and
records its publisher-declared CC0 license, URL, raw candidate facts and decision
reasons. Numeric dataset rider IDs are **not** official UUIDs. Matching requires a
unique official season/class/name and race identity; ambiguous identities,
negative status markers and conflicting positions/points remain held.

Accepted facts live in `external_classifications`, not the official base table.
`vw_effective_classifications` prefers official positions, timing and non-NULL
points. A corroborated external score can fill an official NULL score; provenance
is exposed as `official-api+external` or `external`. Official final championship
rankings remain independent and authoritative. Historical scoring tables are
used to corroborate candidate race scores, **not** to reconstruct final totals.
1949's fastest-lap bonus needs additional evidence.

The premier pilot stages 4,656 candidates: 3,072 accepted, 30 corroborated without
augmentation, and 1,554 held. Accepted facts include **two** independently
cross-checked 1966 Senior TT finishes (Hailwood/Agostini); that is a partial
recovery, not a complete TT classification or recovery of all 106 candidate races.
No external elapsed times, speed, tyre data, negative statuses or `0 Lap`
placeholders are imported as timing. Reference-only archives with unestablished
bulk reuse permissions are not scraped wholesale.

```powershell
python import_external.py                         # Audit only; no writes
python import_external.py --apply --rollback      # Real SQL rollback verification
python import_external.py --apply                 # Verified, repeat-safe facts
python import_external.py --categories 500cc,250cc,125cc,350cc,50cc,80cc --apply
```

After the official expansion, the six-class external audit stages **16,941
candidates: 11,258 accepted, 71 corroborated without augmentation and 5,612 held**.
All 5,892 previously accepted facts remain unchanged; 5,366 additional facts
passed the same identity, position and scoring checks. Repeated imports preserve
the accepted facts and candidate decisions. Most augmentation fills unavailable
race scores, not missing race classifications.

Following the 51-archive pilot, **218 lower-class season/class archives** have
been imported and compared with their official source snapshots. Together with
the 41 historical premier seasons, this is 259 verified archive snapshots.
Lower-class coverage comprises 2,493 race sessions, 42,486 official classification
rows and 6,268 championship-standing rows; 2026 standings remain non-final.

| Class | Seasons | Archives | Race sessions | Classification rows | Standing rows |
|-------|---------|----------|---------------|---------------------|---------------|
| 250cc | 1949–2009 | 61 | 683 | 10,406 | 1,722 |
| Moto2 | 2010–2026 | 17 | 321 | 9,957 | 668 |
| 125cc | 1949–2011 | 63 | 708 | 10,198 | 1,608 |
| Moto3 | 2012–2026 | 15 | 282 | 8,402 | 590 |
| 350cc | 1949–1982 | 34 | 281 | 1,587 | 937 |
| 50cc | 1962–1983 | 22 | 171 | 1,147 | 581 |
| 80cc | 1984–1989 | 6 | 47 | 789 | 162 |

All advertised 2026 race PDFs were
field-verified: **9,097 Moto2 laps across 22 race parts** and **8,053 Moto3 laps
across 21 race parts**. Eight laps have unavailable sector cells; elapsed times
are preserved but ambiguous collapsed sector values are not guessed.
Practice/qualifying timing backfill is a separate stage.

Successful responses were cached and uncached requests paced after respecting
the official API cooldown. Original premier classifications, sessions, laps,
profiles, final standings and shared event metadata remain preserved.
There are still **450 finished historical sessions without official
classifications**, **19 season/class tables without official final standings**
and **18 non-monotonic official point tables** requiring the source warning.
These are source gaps, not evidence that the races or titles never happened.

For 1970 350cc, the official source reports Agostini and Carruthers with 9 and
28 points, but the independently sourced [historical standings](https://en.wikipedia.org/wiki/1970_Grand_Prix_motorcycle_racing_season#350cc_final_standings)
and [L'Équipe](https://www.lequipe.fr/Moto/1970/moto-350cc-classement.html)
report 90 and 58. The former describes the best-six-results rule; its 90 is
counted championship points, not Agostini's gross 135 points from nine wins.
Both championship displays apply these two explicitly sourced corrections only
when the exact final official rider IDs, ranks and original values match.
The SQL standings and exports retain the original official values; the rest of
the table remains unverified and derived championship gaps stay suppressed.
All seven Agostini 350cc title rankings are now
represented alongside his eight 500cc titles, but this does not validate every
supplied point total. Nieto's six 50cc and four 125cc title rankings are available;
the official API has no final standings for his 1979, 1983 and 1984 125cc titles.
Those gaps are not filled by summing incomplete race results. Lower-class
coverage is not yet a claim of complete careers or an independently complete
championship archive.

```powershell
python -m unittest test_import_historical test_load_to_sql test_dashboard
```

## Portable data snapshot

### Standings-only premier backfill

`championship_standings` also includes independent official premier season tables
for **1990–2026**: 1,064 additional rows across 37 seasons. These were imported
without changing any original events, sessions, race classifications, laps,
teams, external facts or earlier standings/profiles. Two previously absent
official riders were added insert-only. Full-row preservation fingerprints and
an exact repeat-run comparison verified those invariants.

```powershell
# Fetch/cache and validate official season/category/calendar/document evidence only.
python import_standings.py --years 1990-2026
# Add the provenance table, then persist only independent standings and new riders.
python import_standings.py --years 1990-2026 --apply --migrate
# Explicit refresh; historical requests normally reuse the paced HTTP cache.
python import_standings.py --years 2026 --apply --refresh
python -m unittest test_import_standings test_export_data
```

For a specifically operator-declared same-day weekend whose official event is
still `CURRENT`, the standings-only importer can accept that event explicitly.
This exception requires its exact event UUID, a nonempty note, a fresh API read,
and a same-day race standings document for that event and class. It does not
assert that the feed is fresh or that the standings are officially final.
Review the live source and back up the affected standings and owner payloads
before applying; the source can change after the race. For example:

```powershell
python import_standings.py --years 2026 --category MotoGP --refresh --operator-current-event <event-uuid> --operator-note "<reason>"
python import_standings.py --years 2026 --category MotoGP --refresh --operator-current-event <event-uuid> --operator-note "<reason>" --apply
```

The same options accept `Moto2` and `Moto3`. Their standings-only refresh requires
an existing `historical_imports` owner and verifies the stored standings against
that owner's previous snapshot before updating them. It retains the race
archive, saves the new source snapshot and previous standings in the owner
payload, and never modifies sessions or classifications. Each class is a separate
transaction; a missing owner, conflicting owner, unexpected missing rider, or
failed verification rolls it back. Existing finality confirmations are
invalidated if their bound snapshot changes. Re-importing a full race archive
still requires the normal archive verification and a current complete snapshot.

### Reviewed season/class finality

Season completion is recorded separately through 2026 (`season_activity` is
`ended` for seasons 1949–2026 and `unknown` outside that declared range). This
operator confirmation does not certify standings finality or data completeness;
2026 imports remain incomplete and are being updated.

The 2026 Valencia event is separately marked complete by operator declaration.
Its event completion status does not alter the official source status or verify
standings finality or archive completeness.

The official feed does not assert that a championship is final. `is_final` is
legacy inferred metadata, not proof. A reviewer can explicitly confirm one
actual source category after verifying an authoritative final classification and
matching the entire stored standings; this does not certify race or timing
archive completeness. Do not treat the latest GP, a standings table, or a year
change alone as finality evidence.

On an existing database, an administrator must apply the additive
`migrations/20261128_02_season_lifecycle.sql` migration before confirmation.
Either importer's `--apply --migrate` also applies it. Coordinate production
migrations separately; absent migration or confirmation reads as `unknown`.
Normal imports never assert finality.

1. Import the class with `--apply --refresh`, then inspect its exact stored source
   label, standings and source snapshots, selecting `standings` for the premier
   standings importer or `historical` for the all-class archive importer.
   The snapshots can be large:

   ```powershell
   python season_lifecycle.py --year 2026 --category "MotoGP™" --import-kind standings --inspect --show-snapshots
   ```

2. Independently review an official MotoGP/FIM document that expressly supports
   finality for that season and class and matches the imported standings. Obtain
   the SHA-256 of the reviewed document's exact downloaded bytes. The evidence
   URL must be a direct HTTPS MotoGP/FIM URL (no redirects). Record the review
   rationale, including the year and class. A nonempty URL or a document titled
   only "world championship classification" is not itself proof of finality.
3. Rerun the same importer with `--apply --refresh --confirm-final`, passing the
   two hashes printed by `--inspect`, the reviewed evidence hash and URL, and
   the note. For example, replace all placeholders:

   ```powershell
   python import_standings.py --years 2026 --apply --refresh --confirm-final --reviewed-standings-sha256 <standings-sha256> --reviewed-snapshot-sha256 <snapshot-sha256> --final-evidence-url <direct-official-url> --reviewed-evidence-sha256 <evidence-sha256> --final-review-note "2026 MotoGP final standings: <review rationale>"
   ```

   For another class use `import_historical.py --years <year> --category <class>`
   with the same confirmation options. Refreshed standings, either importer's
   stored source snapshot, and evidence bytes must still match the reviewed
   hashes. Confirmation failure does not undo the preceding normal import.

Subsequent imports invalidate confirmation when source snapshots or standings
change; returning to old data does not restore it. Review and confirm again.
For a known correction, explicitly invalidate first:

```powershell
python season_lifecycle.py --year 2026 --category "MotoGP™" --unfinalize "Correction pending review"
```

The reader `read_season_status(conn, year, exact_category)` returns
`official_final` with evidence only while the recorded snapshots and current
stored standings match; otherwise it returns `unknown`. A consumer must also
compare `evidence.standings_sha256` against `standings_digest` of the exact
displayed raw rows, especially when using cached data. Database errors are not
silently treated as confirmation. Changes outside these importers are detected
while mismatched, but must be explicitly invalidated if reverted; do not make
direct SQL changes to reviewed standings without unfinalizing first.

Paddock exposes this reviewed state as `lifecycle` on championship responses and
each rider-season record. It checks the complete original stored standings
before any independently sourced display correction; the correction retains
its separate provenance. A confirmed snapshot automatically enables final
standings, final ranks and title wording for any supported season/class.
Missing, stale, unmigrated or ambiguous class evidence remains explicitly
unverified, not an inferred in-progress state. Refreshed API responses update
the labels without yearly frontend edits.

The rider season-record table shows available standings ranks without repeating
"finality unverified" on every row. Only reviewed snapshots receive "verified
final"; the table explains that pending snapshot verification is separate from
whether racing has ended. It does not infer season completion from a year or
the legacy flag.

Legacy rider-season `is_final` flags and title-candidate counts remain
compatibility metadata. Paddock presents unreviewed candidates as rank-one
season records, preserving their original positions and counts rather than
claiming reviewed titles. Confirmed title wording requires matching lifecycle
evidence. Race counts, latest imported margins and timing coverage remain
independent even when the championship snapshot is confirmed final.

`standings_imports` stores the complete payload, source URL/hash, calendar,
category identity, supplied PDF/XML links, row count and legacy finality flag separately from
`historical_imports` (race archives). Original source labels/ranks/points remain
unchanged. Empty source tables are recorded as gaps, never reconstructed from
race totals. Unowned conflicting existing standings or unexpected stored riders
stop the transaction instead of being silently overwritten/deleted.

The importer verifies the document round against elapsed official calendar
events. PDF and XML references can disagree: for example, the 2000 API links an
earlier Valencia PDF and an Australian XML; several modern XML links lag their
PDF. Both are retained, and the latest verified round (race over sprint) is used
for as-of evidence, not as permission to alter the API's actual scores. A narrow
2001 XML `BRA` to API `RIO` event-code mapping is supported: the official XML
header explicitly names the Cinzano Rio GP.

**2026 is provisional.** The current calendar lists Valencia on November 29,
after Portugal on November 22. Past, non-current seasons with last-round
evidence are final; the current season remains conservatively non-final.
Marc's stored rank-one rows now include nine completed title-winning final
tables (2010/125cc, 2012/Moto2 and seven MotoGP seasons through 2025) plus
provisional 2026/MotoGP rank one. His separately confirmed tenth title must not
be denied or inferred merely by counting final tables. Follow-up work is tracked
for independent confirmed-title evidence and for remaining source gaps,
anomalous scores and lower-class timing coverage.

### Compressed snapshots

`python export_data.py --output exports\motogp-data-2026-11-27-standings.tar.xz` creates a
maximum-compression, consistent CSV snapshot of all application tables, including
source provenance, live schema/keys, a convenient flat results file, quality
metadata and verified checksums. `python export_data.py --verify <archive>`
validates it offline. See [the export guide](docs/data-export.md) for reproduction,
encoding, consumption and restoration instructions, and
[the rights notice](docs/data-rights.json) for source-specific licensing.
The combined dataset has **no blanket redistribution license**; archives remain
local and Git-ignored pending permission review.

The refreshed 2026-11-27 standings snapshot contains 14 base tables / 527,766
rows, plus 107,714 effective results in the convenience CSV, compressed to
**12,586,236 bytes (12.59 MB)**. Its versioned
[manifest](exports/motogp-data-2026-11-27-standings.manifest.json) records per-file
counts, hashes, source revision and encoding; the data archive itself is local
only. This includes 8,578 championship standings and 37 standings-only import
records. The [original manifest](exports/motogp-data-2026-11-27.manifest.json)
remains available for the earlier 13-table snapshot.

### Rider biographies and infographic assets

`python rider_profiles.py --season 2026` produces a separate local catalog of
official birth date/place, reported height and season/team-scoped media
references, joined only through explicit official profile/results UUID links.
It preserves missing data and holds conflicting identities rather than matching
names or reusing an old team's imagery for a current season.

See [rider profiles and media](docs/rider-profiles.md) for reproduction, the
additive enrichment API, field semantics, image design requirements and rights
limitations. Official photographs/number graphics are not automatically approved
for display. The reviewed references in `media_catalog.json` retain their own
source-specific permissions; no blanket license is asserted.

The shared reviewed biography catalog covers 21 champions selected at the
requested threshold: at least two 500cc/MotoGP titles, or five titles combined
across lower classes. All 21 have sourced birth dates/cities; unavailable
heights and other facts stay null. `build_champion_biographies.py` reproduces
the selection from a verified export without treating incomplete recorded
title counts as complete career totals. Photography permission remains separate.

## API Reference

The script uses these endpoints (all free, no auth required):

| Endpoint | Purpose |
|----------|---------|
| `GET /motogp/v1/results/seasons` | List available seasons |
| `GET /motogp/v1/results/events?seasonUuid=...&isFinished=true` | Finished events |
| `GET /motogp/v1/results/categories?eventUuid=...` | Categories (MotoGP/Moto2/Moto3) |
| `GET /motogp/v1/results/sessions?eventUuid=...&categoryUuid=...` | All sessions |
| `GET /motogp/v1/results/session/{id}/classification` | Session classification |

Base URL: `https://api.motogp.pulselive.com`

Lap-by-lap and sector data is parsed from official PDF timing sheets at `https://resources.motogp.com/files/results/{year}/{event}/{category}/{session}/Analysis.pdf`

## Web Dashboard and SQL Loader: Passwordless Authentication

The Streamlit dashboard (`dashboard.py`) and SQL loader (`load_to_sql.py`) use
Microsoft Entra access tokens, not SQL usernames or passwords. The Excel-only
downloader is unchanged.

Install the full app dependencies with `pip install -r requirements.txt`. The
dashboard and loader also require **ODBC Driver 18 for SQL Server** on the host;
the Docker image installs it.

| Variable | Default / purpose |
|----------|-------------------|
| `MOTOGP_SQL_SERVER` | `motogp-sql-srv.database.windows.net` |
| `MOTOGP_SQL_DATABASE` | `motogpdb` |
| `MOTOGP_SQL_AUTH` | `managed-identity` in ACA; `azure-cli` locally |
| `AZURE_CLIENT_ID` | Optional client ID of an attached user-assigned managed identity; omit for system-assigned identity |

`MOTOGP_SQL_CONN_STR` and the loader's `--conn-str` option are no longer supported.
Remove the old environment variable rather than moving its password elsewhere.
Every new connection, including reconnects after sleep or network interruption,
requests a valid token from Azure Identity.

### One-time Azure setup

1. Sign in using `az login`, select the existing app's subscription, and ensure the
   SQL logical server has a Microsoft Entra administrator configured. Creating
   database users must be done as that administrator or another authorized Entra
   principal, connected to **motogpdb**, not `master`.
2. Enable a system-assigned identity on the existing Container App:

   ```powershell
   az containerapp identity assign --name motogp-data --resource-group motogp --system-assigned
   ```

3. In `motogpdb`, create the app's Entra database user and give it **read-only**
   access. If the user already exists, skip `CREATE USER`.

   ```sql
   CREATE USER [motogp-data] FROM EXTERNAL PROVIDER;
   ALTER ROLE db_datareader ADD MEMBER [motogp-data];
   ```

   The name must resolve to the Container App's managed identity. If Entra
   contains duplicate display names, use the identity's `principalId` with
   `CREATE USER ... FROM EXTERNAL PROVIDER WITH OBJECT_ID = '<principalId>'`.
   If directory lookup fails, an Entra administrator must resolve the directory
   permissions before proceeding. Azure resource roles such as Contributor
   do **not** grant database access.
4. Grant a separate Entra user/group for local imports read/write access. Replace
   `motogp-importers` with your actual Entra group name:

   ```sql
   CREATE USER [motogp-importers] FROM EXTERNAL PROVIDER;
   ALTER ROLE db_datareader ADD MEMBER [motogp-importers];
   ALTER ROLE db_datawriter ADD MEMBER [motogp-importers];
   ```

   The loader updates existing tables; it does not need `db_owner` or DDL rights.
   Do not grant the dashboard identity write permissions.
5. Run `.\scripts\redeploy-app.ps1`. It checks that a system-assigned identity
   exists, builds the new image, selects managed-identity authentication, and
   removes the legacy connection-string environment variable. Existing network
   and firewall restrictions still apply.
6. Verify dashboard queries work through the deployed managed identity and local
   imports work with the authorized Entra identity. Then retire old revisions
   that contain the embedded credential and remove any unused SQL password
   secrets. **Rotate the previously committed SQL password**: removing it from
   current files does not remove it from Git history or old container images.
   Once all SQL clients have migrated, an administrator can enable
   **Microsoft Entra-only authentication** on the SQL server to disable SQL
   password logins entirely. This affects every database/client on that server,
   so check other consumers first.

The existing redeploy script expects a system-assigned identity. A user-assigned
identity is also supported by the Python connection helper, but requires attaching
that identity to ACA, granting it SQL access instead, and deploying with its
`AZURE_CLIENT_ID`.

### Local development and imports

Use your own authorized Entra identity, not the dashboard's managed identity:

```powershell
az login
streamlit run dashboard.py
python load_to_sql.py --year 2026
```

For a different server/database, set `MOTOGP_SQL_SERVER` and
`MOTOGP_SQL_DATABASE`. Token acquisition failures are reported explicitly; the
app never falls back to password authentication. Azure CLI credentials expire,
so run `az login` again if Entra requests a fresh sign-in.

## Classic contributing records and exact navigation

Classic's contributing-record panels retain the original report's SQL groups,
filters, scoring rules and missing-value behavior. They expose the complete
inputs needed to explain a selected aggregate, not just its winning or displayed
rows. Source counts and totals are checked against the original parent groups;
incomplete or changed membership is reported rather than silently substituted.

Source tables and exact-record selectors are paged in groups of at most 50.
The **Go to source row** control selects an ordinal within the active cohort;
navigation uses the stored event/session/rider identity, or the full lap identity,
not that ordinal. Changing a source scope resets its page and selection.
Classification and Circuit links preserve the selected source record, page and
report filters on return. Unfinished sessions cannot open classification actions.
Standing-only sources expose season/rider actions, not invented race or lap links.

The source panels cover Home/archive cells, profile and career views,
championship GP prefixes, Teams/Constructors, Rankings, Grid/Reliability, timing,
Circuit aggregates and the Cross-Year reports. In particular:

- Timing panels retain the exact samples, ties, comparison cohorts and LOWESS
  inputs used by the existing plots; a raw lap can open its exact classification.
- Championship and Bump ranking sources include every contributing display-name
  group in the selected GP prefix, not only the displayed top riders.
- Bar Chart Race sources include intervening unsampled GPs and undisplayed
  ranking groups. Complete-cohort totals are grouped once for validation, rather
  than rescanning every raw row for each input group. The Start frame has no
  recorded inputs.
- Tyre Whisperers retains GP/display-name grouping and primary lap-number order.
  Equal lap numbers across race parts are ordered by session ID, then rider ID,
  so first/last-third membership does not depend on SQL row arrival order.
  Split-race groups can therefore differ from earlier order-dependent scores.
- Concentration and Dominance keep stored standings scores separate from the
  race/sprint or race-only inputs used by their existing denominators and rates.
- Constructor Eras retains each actual class's denominator and the complete
  inputs to its leader/Other mapping.

Tyre Whisperers' explicit **All contributing Grands Prix** selection survives
classification/Circuit returns. Teams/Constructors retain both their valid empty
optional name-group selection and their visibly selected explicit All option;
both use the original unfiltered membership. Legacy saved selections remain
supported without changing calculations.

Callbacks from widgets removed during navigation leave the restored semantic
selection unchanged; they do not invent a replacement year or event.

Stored `is_final` source eligibility does not establish reviewed official
finality. The existing lifecycle readers, operator-ended/event-completion
captions and standings verification rules remain separate from archive coverage
and source membership. Exact-record keyboard controls provide a fallback where
native chart-pointer selection is unavailable; they are not evidence that every
touch chart interaction has been accepted.

## License

MIT
