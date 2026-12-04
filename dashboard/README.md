# Isnād Research Dashboard

One site holds two dashboards, built together from the repository's research files:

| Dashboard | Address | Guide |
|---|---|---|
| **Isnād dashboard**: narrations, isnāds, unique chains, books and the transmission network | <https://ae-903.github.io/jarh/> | this file |
| **Ṭabaqāt dashboard**: who each narrator is, the generation (ṭabaqa) quoted for each from *Taqrīb al-Tahdhīb*, and each narrator's distance from ʿĀʾisha route by route | <https://ae-903.github.io/jarh/tabaqat/> | [docs/TABAQAT.md](docs/TABAQAT.md) |

For collaborators, open a link. The pages always show the latest successfully deployed data. You don't need to clone anything, install anything or run any commands. See [Deployment and privacy](#deployment-and-privacy) for when the site is published.

The isnād dashboard reads the repository's `narrations/` directory and lets you explore every narration, every recorded isnād, every narrator and every hadith book. It separates **how many chains were recorded** (occurrences) from **how many genuinely distinct chains there are** (unique isnāds). It also draws a global, interactive transmission network.

Both dashboards take narrator identity from one register, `dashboard/config/narrator_identities.toml`. How to add a name, a classification, a list entry or new research is described in [docs/TABAQAT.md](docs/TABAQAT.md).

---

## Contents

1. [Sections of the dashboard](#sections-of-the-dashboard)
2. [How the data stays up to date](#how-the-data-stays-up-to-date)
3. [Counting methodology](#counting-methodology) (definitions, formulas, worked examples)
4. [Narrator identity resolution](#narrator-identity-resolution)
5. [Hadith books (sources)](#hadith-books-sources)
6. [The transmission network](#the-transmission-network)
7. [Recording scholarly decisions](#recording-scholarly-decisions-dashboardconfig)
8. [Deployment and privacy](#deployment-and-privacy)
9. [Running locally / development](#running-locally--development)
10. [Troubleshooting](#troubleshooting)
11. [Known limitations](#known-limitations)
12. [Directory structure](#directory-structure)

---

## Sections of the dashboard

| Section | What it answers |
|---|---|
| **Overview** | Headline totals: narrations, isnād occurrences, unique complete isnāds, unique core routes, duplicates, cross-book and source-exclusive isnāds, narrators and books. Every figure has a definition tooltip (ⓘ), and selecting a card opens the matching records. |
| **Unique Isnād Analysis** | Duplication rate, unique-chain ratio, repeated isnāds, potential duplicates, source exclusivity per book, chain-overlap relations, the most widely shared transmission segments, and core routes shared by several complete isnāds. |
| **Global Isnād Network** | The interactive graph of every recorded isnād, with six counting modes, weighting, filters, search, isolation, neighbourhoods, connected networks, three layouts, and PNG/JSON export. |
| **Unique Isnād Explorer** | Every unique isnād with all of its recorded occurrences. You can filter, sort, expand rows, view the evidence, visualise a chain and compare two chains side by side. |
| **Narration Explorer** | Every narration record, with its counts, references and completeness. Opening a record draws its isnāds as a branching transmission tree. |
| **Narrator Explorer** | Every identified narrator and every unresolved name reference: aliases, Arabic forms, evidence, teachers/students, isnāds and narrations. |
| **Hadith Books & Sources** | Per-book statistics, the overlap matrix (absolute counts or Jaccard), UpSet-style book combinations and each book's contribution. |
| **Statistical Analysis** | Distribution charts: lengths, repetition, books per isnād, per folder and per book, top narrators and relationships, and collection growth. |
| **Data Quality & Audit** | Provenance (commit, time, counts), every issue with a link to its file, the identity-review queue, potential matches, duplicate-group evidence, routes not counted separately, unresolved occurrences and the methodology. |

At the top right you can switch between two **identity standards**: **Confirmed** (conservative, the default) and **Provisional** (which also accepts potential identity matches). The CSV/JSON export buttons export exactly the rows currently filtered.

---

## How the data stays up to date

```
any change ─► pushed or merged to main ─► GitHub Actions (.github/workflows/dashboard.yml)
   1. checks out the repository (full history)
   2. runs the unit, deduplication and real-data tests
   3. scans narrations/ recursively, parses and validates every record; reads the narrator profiles
      and the supplementary lists; inventories every other folder
   4. resolves narrator identities, recalculates canonical isnāds, duplicates, overlaps and all statistics,
      the ṭabaqa classifications and the transmission levels
   5. builds the static site (both dashboards, versioned assets) and runs the browser tests of both
   6. deploys it ─► the same permanent URLs now show the new data
```

* The workflow runs automatically for **every** change on `main`, whatever folder it touches, and builds and tests every pull request without deploying it. The triggers have no path list, so a change in a folder added later cannot be missed.
* You can run it by hand under **Actions → Isnād and Ṭabaqāt dashboards → Run workflow** (`workflow_dispatch`).
* Generated data is **never committed**. It is rebuilt from scratch on every run, so additions, edits, renames, moves and deletions are all reflected and nothing stale remains.
* Runs on `main` are queued one after another, and the deploy job skips itself if a newer commit already exists. An older dataset can therefore never replace a newer one.
* If any step fails, nothing is deployed and the last successful deployment stays online. The run log and the job summary show what failed.
* Every page shows when the dataset was generated (in UTC), the commit it came from, the methodology version and the parsing counts, separately from your own browser time.

---

## Counting methodology

The only source of narration records, isnāds and counts is **`narrations/`**. The other research folders never add a record or an isnād: `narrators/` and the supplementary lists (`muallaq/`, `muntaqi_reports/`, `mursal_reports/`) are read by the Ṭabaqāt dashboard as profiles and as annotations on existing records, and `master-pdfs/` is listed but not machine-read (see [docs/TABAQAT.md](docs/TABAQAT.md)). The dashboards' own configuration in `dashboard/config/` records scholarly decisions (see below).

### Narration records

Every Markdown file under `narrations/` (`.md`, `.markdown`, or no extension) is one **narration record**, identified by its `Narration ID`. Other files are handled as follows:

* `README*` files are folder metadata (book title, compiler, narration prefix) and are never counted.
* Files of other types are reported as *not parsed*.
* A file without an ID uses its filename and is reported.

### Isnād occurrences

Each chain line in a record's **Isnad Flow** section is one recorded chain statement. All of the repository's formats are supported: `**English — Route N:**`, `**Route N — English:**`, inline `**English:** …`, the al-Muʿjam al-Kabīr layout, and route sections such as `## Route 1`. The logical order is always *collector first, earliest authority last*, whichever arrow glyph (→ or ←) is used.

**Coupled narrators** are explicitly attested parallel routes:

* `A / B` at one level
* `A and B`
* `[X → Y] / [Z → W] → …`

Each stated branch becomes its own **route**. No route is ever created by combining branches that a record does not state. Lines with more than one junction are flagged for review.

```
Recorded routes     = all routes in all Isnad Flow sections
Total occurrences   = recorded routes − repeated references to an already counted source occurrence
```

A *repeated reference* is either a route that the record says it reproduces from another record, or a second file that carries the same Narration ID. An example of the first is *Mishkāt al-Maṣābīḥ*, which "does not reproduce the complete isnad. The following chain is from … Ṣaḥīḥ Muslim (MUS-1422c)". Such routes stay visible under **Audit → Not counted separately**.

Arrow chains in commentary sections (comparisons, notes, "alternative chains identified by …") are **not** occurrences. Their number is reported in the audit.

### Canonical (complete) isnāds

Every occurrence is turned into the **ordered sequence of narrator identities**, with citation links (e.g. `Ibn Kathīr (citation) → …`) marked separately from direct transmission:

```
canonical key  = id₁ › id₂ › … › idₙ          (› = narrated from, ~ = cited without a stated hearing)
chain ID       = "CH-" + first 10 hex digits of SHA-1(canonical key)     (provisional standard: "PCH-")
```

The identifier depends only on the narrators and their order. It is the same whatever the book, file name, folder or reference format. Order matters: the same narrators in a different order form a different isnād.

```
Unique complete isnāds   = number of distinct chain IDs
Duplicate occurrences    = classified occurrences − unique classified isnāds
Duplication rate         = duplicate occurrences ÷ classified occurrences × 100
Unique chain ratio       = unique classified isnāds ÷ classified occurrences × 100
```

A **classified** occurrence meets all three conditions:

* it is complete (no omitted-link placeholder, and not described as contextual or not reproduced);
* it contains no unnamed or descriptive references;
* every narrator is resolved under the selected identity standard.

Unresolved occurrences are counted in the totals but reported separately, so that rates are not distorted.

**Worked example** (the specification's hypothetical):

| Book | Recorded chain |
|---|---|
| A | N1 → N2 → N3 → N4 |
| B | N1 → N2 → N3 → N4 |
| C | N1 → N2 → N5 → N4 |
| D | N1 → N2 → N3 → N4 |

The result is 4 occurrences and 2 unique isnāds, so the duplicate occurrences are 4 − 2 = 2. One distinct isnād occurs more than once and appears in several books; one is exclusive to Book C. This exact example is an automated test (`dashboard/tests/test_deduplication.py`).

### Core transmission routes

A complete isnād begins with the collector who records it. Two books that transmit the same route through different collectors therefore have different complete isnāds. The **core route** removes only the **documented compiler-side segment**, which is the part that the record's own numbered *Chain of Transmission* excludes:

* the collector at the head of the flow;
* "transmitter(s) of the compilation" blocks;
* an explicit `0. … (compiler)` entry;
* a citing author marked `(citation)`.

If the record does not document this, the dashboard falls back to the first flow element when it matches the record's (or the book's) Compiler field. Otherwise no core route is assigned; nothing is guessed, and the count is shown as *Core route undetermined*.

```
core key  = identities after the compiler-side segment
            (prefixed by a GAP marker if the removed segment contained an omitted link)
```

Worked example:

* Book X records `Compiler X → B → C → D`; Book Y records `Compiler Y → B → C → D`.
* The two records' chain lists both begin at B.
* This gives 2 unique complete isnāds and 1 unique core route.
* The pair is listed as *same core route; differ only in the documented compiler-side segment*.

Shared *segments* are never counted as duplicates. Overlap is analysed separately, with these relations:

* same core, different compiler side;
* one chain extends another at the collector end;
* one chain stops earlier at the authority end;
* the chains differ by one narrator;
* a common ending;
* a common beginning;
* a shared intermediate segment.

### Partial, incomplete and abbreviated chains

* **Placeholders.** `[Unspecified upper chain]`, `[Abbreviated citation]`, `[cited source; …]` and similar entries are omitted links (gaps). They are not narrators.
* **Gaps in canonical keys.** A gap stays in the canonical key as a unique marker, so an incomplete chain is never merged with a complete one.
* **Matching incomplete chains.** Two incomplete chains whose recorded parts match exactly are listed only as *potential duplicates*.
* **Unnamed narrators** ("his paternal uncle", "a man of Quraysh") and **descriptive text** ("letter attributed to …") are unresolved references. They are kept separate and make their occurrence unclassified.
* **Abbreviated chains** that start with a citation are kept with the citation marked. Their core route starts at the cited source.

---

## Narrator identity resolution

Identity is resolved conservatively and every decision records its evidence.

**The narrator register comes first.** `dashboard/config/narrator_identities.toml` gives every person one permanent narrator ID. A mention that the register resolves (through an ID written in the narration file, a reviewed mapping, a record-scoped alias or a global alias) receives that ID, and the name-based rules below are not applied to it. The register, its resolution order and the way to extend it are described in [docs/TABAQAT.md](docs/TABAQAT.md#6-narrator-identity-the-register).

The rules below apply to the mentions the register leaves unresolved. There are two standards.

### Confirmed standard (default, authoritative)

Two mentions are the same narrator only if one of the following holds:

1. **Identical specific name form.**
   * Differences that are purely orthographic are ignored: letter case, ʿ/ʾ/'/’ glyphs, spacing and punctuation, `b.` for `ibn`, and final *-ah* / *-a* (ʿUrwah = ʿUrwa).
   * Diacritics are **kept** (Ḥāmid ≠ Ḥamīd).
   * *Specific* means at least two identifying components that are not just very common given names.
2. **Documented in the record itself:**
   * a bracketed editorial expansion (`Abū Salama [ibn ʿAbd al-Raḥmān]`);
   * a parenthetical alternative name (`Abū Kurayb (Muḥammad ibn al-ʿAlāʾ)`);
   * the name at the same position in the record's numbered *Chain of Transmission*, accepted only when the names are structurally compatible;
   * the record's *Compiler* field, for the collector heading the chain.
3. **Full structural agreement.** A form of three or more components agrees in kunya, ism, nasab (in order) and nisbas with exactly one longer form, which only adds components. For example, `Abū Bakr Aḥmad ibn al-Ḥusayn al-Bayhaqī` matches `… ibn al-Ḥusayn ibn ʿAlī al-Bayhaqī`.
4. **The scholarly register** (`dashboard/config/narrator_identities.toml`, `status = "accepted"`; the older spelling `"confirmed"` is read as the same).

**Short or common names stay separate.** Short name forms (a single component such as `Ibrāhīm`, `Maʿmar`, `al-Zuhrī`, `Abū Muʿāwiya`) and very common two-part names (`Muḥammad ibn ʿAmr`, `Isḥāq ibn Ibrāhīm`) are **not** merged across records unless one of the rules above applies. Each is kept as a separate, *record-scoped* identity (shown in amber) and makes its occurrence unclassified. The unique count under this standard is therefore an upper bound.

### Provisional standard (labelled, for exploration)

This standard additionally accepts *potential matches*, each stored with its reason:

* the same spelling apart from diacritics or apostrophes;
* identical name components;
* an identical Arabic name;
* near-identical spelling (a possible typo);
* a short or common form that agrees structurally with exactly one identified narrator;
* a candidate chosen because it shares a teacher or student. This check is **direction-aware**: "Yaḥyā" who narrates *from* Muḥammad ibn ʿAmr is matched with a narrator who narrates from him, not one who narrates to him.

Kunya and nasab are distinguished: "Abū Usāma" never matches "al-Ḥārith ibn **Abī** Usāma".

Forms that agree with several narrators, where context does not decide, are listed as **ambiguous identities** and are never merged.

The **Audit → Identity review** queue ranks every unresolved name form by the number of occurrences it affects. It shows the provisional identification and gives a ready-to-paste register entry.

---

## Hadith books (sources)

* **Book identifier.** A book is identified by the narration-ID prefix, which each folder README documents as the *Narration prefix* (e.g. `MUS` for Ṣaḥīḥ Muslim).
* **Titles and compilers** come from the records' own *Compilation*/*Compiler* fields; the most frequent value is used.
* **Folders are not books.** A book stored in a nested folder is still one book, e.g. *Siyar Aʿlām al-Nubalāʾ* inside the Usd al-Ghāba folder. Records with no prefix fall back to their folder and are reported.
* **Same title, different compilers.** Books that share a title but have different compilers stay separate and are labelled with the compiler (e.g. the two works titled *al-Muṣannaf*).
* **Mapping prefixes.** If two prefixes ever denote the same book, map them in `dashboard/config/sources.toml`.

```
Cross-source isnād       : attested in ≥ 2 distinct books
Source-exclusive isnād   : attested in exactly one book (of this collection — not all hadith literature)
Additional attestations  : Σ over cross-source isnāds of (books − 1)
Overlap(a, b)            : |chains(a) ∩ chains(b)|
Jaccard(a, b)            : |chains(a) ∩ chains(b)| ÷ |chains(a) ∪ chains(b)|
Contribution(a)          : number of isnāds attested only in book a
```

---

## The transmission network

* **Nodes and edges.**
  * Each node is a narrator identity under the selected standard. Unresolved or unnamed references are separate nodes (dashed amber, or red diamonds).
  * Each arrow is a documented relationship pointing from a narrator to the person they narrated **from**, the same direction as the files' Isnad Flow lines.
  * Dashed arrows are citations without a stated hearing.
* **Only recorded chains are drawn.** A path through the network that no record states is not an isnād.
* **Size and width** reflect either total recorded occurrences or the number of distinct chains. Use the second so that a chain copied into many books does not dominate a view of distinct routes.
* **Modes:**
  1. all recorded occurrences;
  2. unique complete isnāds;
  3. unique core routes (the compiler-side edges are excluded);
  4. isnāds shared by several books;
  5. source-exclusive isnāds;
  6. potential-duplicate or unresolved isnāds.
* **Layouts:**
  * force-directed;
  * hierarchical (earliest authority at the top, collectors at the bottom);
  * individual-chain, used automatically when a chain, narration or narrator's chains are isolated.

---

## Recording scholarly decisions (`dashboard/config`)

* `narrator_identities.toml` is the narrator register: one `[[identity]]` per person with a permanent ID, global aliases, record-scoped aliases (`[[identity.scoped]]`), reviewed occurrence mappings (`[[mapping]]`), `[[distinct]]` rules that keep people apart and `[[possible_duplicate]]` notes. The file itself documents the format.
* `tabaqat.toml` holds the ṭabaqa scheme, the quoted classifications and the recorded lookups.
* `collections.toml` lists the folders the build reads, the adapter for each and the annotation types.
* `sources.toml` holds prefix aliases and title overrides.

[docs/TABAQAT.md](docs/TABAQAT.md) explains each file with recipes, and `python3 dashboard/scripts/suggest_register_entries.py` prints ready-to-paste register entries for the names that are not resolved yet.

These files are version-controlled, so every decision is traceable in git history. They are applied automatically by the next build. Nothing in `narrations/` is ever modified.

---

## Deployment and privacy

One deployment publishes both dashboards: the isnād dashboard at the root of the site and the Ṭabaqāt dashboard in `tabaqat/`.

**A public repository is published by every successful run on `main`.** On 4 December 2026 the repository was public and GitHub Pages was enabled for it.

**A private repository is published only on an explicit decision.** For a private repository owned by a personal account, GitHub Pages:

* requires GitHub Pro;
* produces a **publicly accessible** site, because access-controlled ("private") Pages exist only for organisations on GitHub Enterprise Cloud.

To avoid publishing private research data by accident, the deploy job **does not publish from a private repository** unless the owner explicitly allows it.

**Option A: GitHub Pages (public URL `https://ae-903.github.io/jarh/`).** Use this if the team is content for the dashboard to be publicly reachable, or if the repository is public or on Enterprise Cloud with private Pages.

1. Settings → Pages → *Build and deployment* → Source: **GitHub Actions**.
2. If the repository stays private: Settings → Secrets and variables → Actions → **Variables** → New repository variable `DASHBOARD_ALLOW_PAGES_DEPLOY` = `true`. Setting it is the explicit approval.
3. Actions → *Isnād and Ṭabaqāt dashboards* → **Run workflow** (or push any change). The deploy job prints the URL.

**Option B: access-controlled hosting on Cloudflare Pages with Cloudflare Access (free for small teams).** This gives the same permanent link and automatic updates, but visitors must log in.

1. Create a Cloudflare account and an API token with the *Cloudflare Pages: Edit* permission.
2. Add repository **secrets** `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`, and a repository **variable** `DASHBOARD_CLOUDFLARE_PROJECT`, for example `jarh-dashboard`.
3. Run the workflow. The `deploy-cloudflare` job publishes to `https://<project>.pages.dev`.
4. In Cloudflare Zero Trust → Access → Applications, protect that hostname with a policy listing the collaborators' e-mail addresses (one-time PIN or GitHub login).

The site sets `noindex` and makes no third-party requests. All libraries are served locally from `assets/vendor/`.

---

## Running locally / development

The steps need Python 3.11 or newer and nothing else. Node.js and Playwright are only needed for the browser tests.

```bash
python dashboard/scripts/generate_dashboard_data.py          # writes dashboard/data/*.json for both dashboards
python -m http.server 8000 --directory dashboard             # http://localhost:8000/ and http://localhost:8000/tabaqat/
python -m unittest discover -s dashboard/tests -p "test_*.py"  # 214 tests
python dashboard/scripts/build_site.py                       # assembled site in dashboard/_site/
node dashboard/tests/browser/browser.cjs http://localhost:8000/   # browser tests of the isnād dashboard (needs Playwright)
node dashboard/tests/browser/tabaqat.cjs http://localhost:8000/   # browser tests of the Ṭabaqāt dashboard
```

`generate_dashboard_data.py --check` validates without writing, and exits with status 1 if the generated data is internally inconsistent or if the register, the classifications or the list of collections contain an integrity error.

**Tests** (all use temporary fixtures; the real data is only read):

* `test_deduplication.py`: the specification's example and scenarios 1–10.
* `test_updates.py`: additions, edits, deletions, renames and moves.
* `test_parsing.py`: the parser and name normalisation.
* `test_repository_data.py`: independent checks against the real `narrations/`.
* `test_history.py`: commit dates and the growth chart are the same whichever version of git built them.
* `test_tabaqat_*.py` and `tests/browser/tabaqat.cjs`: the Ṭabaqāt dashboard (identity, classifications, levels, inputs, datasets, the real collection, the published site). See [docs/TABAQAT.md](docs/TABAQAT.md#12-running-locally-and-testing).

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Workflow failed at *tests* | Open the run log. A failing test names the scenario. If the narration format changed, the parser may need an update. |
| Workflow failed at *generate* with "internal validation" | A line that begins `blocking [...]` names an integrity error in `dashboard/config/` or in a narrator ID written in a record: one ID for two people, an alias accepted for two people, a reference to an ID that does not exist, an accepted classification without its quotation. Correct the entry it names; see [docs/TABAQAT.md](docs/TABAQAT.md#11-what-stops-publication-and-what-does-not). Any other listed inconsistency is a bug in the generator. Either way the previous deployment stays online. |
| Deploy job skipped | For a private repository, set `DASHBOARD_ALLOW_PAGES_DEPLOY` (see above). The job also skips when a newer commit exists, because that commit's run deploys instead. |
| Deploy failed: "Get Pages site failed" | GitHub Pages is not enabled with Source = GitHub Actions. |
| Page says the data could not be loaded | The deployment is incomplete; re-run the workflow. Locally, run the generator first and serve the folder over HTTP rather than opening the file directly. |
| A record is missing | Check *Audit → Issues* for "file-not-parsed" or "missing-flow-section". |
| A name is not recognised on the Ṭabaqāt dashboard | It is listed under *Review → Unresolved mentions*. Run `python3 dashboard/scripts/suggest_register_entries.py --record <ID>` and add the entry to the register. |
| A new folder is not read | Add it to `dashboard/config/collections.toml`. Until then its files are listed under *Review → Files and formats* as "not configured". |

---

## Known limitations

* **Conservative identity resolution.** A short or shared name (e.g. "Sufyān", "Abū Kurayb") is resolved only where the register records, with evidence, who is meant in that record. Mentions without such an entry stay unresolved and make their occurrence unclassified; the identity-review queue shows the impact of each.
* **Complete chains rarely repeat exactly.** Complete isnāds include each book's own collector, so exact repeats across books are rare. Most repetition appears in core routes and shared segments, which the dashboard reports separately.
* **Compiler-side boundary.** This depends on each record's documentation. It is undetermined where a record's chain list cannot be aligned with its flow.
* **Commentary chains are not counted.** Chains mentioned only in commentary or comparison sections are not occurrences.
* **Growth chart.** This counts narration files over git history only; earlier versions' isnāds are not re-parsed.
* **Methodology changes are versioned** (`METHODOLOGY_VERSION` in `scripts/isnad_dashboard/__init__.py`), and the version is shown on every page.

---

## Directory structure

```
dashboard/
├── index.html, css/, js/ (app, store, table, charts, common, views/*)   isnād dashboard (static front end)
├── tabaqat/ (index.html, css/, js/: app, state, data, filters, drawer, ui, views/*)   Ṭabaqāt dashboard
├── assets/ (favicon, vendor/: Chart.js, Cytoscape.js, dagre, cytoscape-dagre + licences)
├── config/ (narrator_identities.toml, tabaqat.toml, collections.toml, sources.toml)   scholarly decisions
├── docs/TABAQAT.md                     guide to the Ṭabaqāt dashboard and to contributing
├── data/   (generated JSON; git-ignored)
├── scripts/
│   ├── generate_dashboard_data.py      scan → parse → resolve → deduplicate → classify → validate → write
│   ├── build_site.py                   assemble the static site (both dashboards) with versioned assets
│   ├── suggest_register_entries.py     ready-to-paste register entries for unresolved names
│   └── isnad_dashboard/                markdown, flows, records, discovery, identity, analysis, pipeline, output, history, metrics,
│                                       register, canonical, schemes, levels, annotations, profiles, inventory, tabaqat
└── tests/  (unittest suites + browser/ Playwright checks of both dashboards)
.github/workflows/dashboard.yml         build, test and deploy on every change
```
