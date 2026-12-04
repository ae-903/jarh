# The Ṭabaqāt dashboard

**Live:** <https://ae-903.github.io/jarh/tabaqat/>. The isnād dashboard is one level up, at <https://ae-903.github.io/jarh/>; each page links to the other.

The Ṭabaqāt dashboard answers three questions about the narrators of this collection:

* **Who is who?** Every person has one permanent narrator ID, however many ways the name is written.
* **Which generation?** The ṭabaqa that a named biographical scheme assigns to the person, quoted from its source.
* **How far from ʿĀʾisha?** The number of transmission steps between the narrator and ʿĀʾisha in each recorded route.

Nobody edits its data by hand. The site is rebuilt from the repository's research files every time the default branch changes, and it says openly what is still unresolved.

This guide has two parts. Sections 1–5 explain what the pages show and how the numbers are counted. Sections 6–10 are for contributors who add a name, a classification, a list entry or new research. Sections 11–14 cover publication, local use, tests and the research that is still open.

## Contents

1. [Two measures that are never mixed](#1-two-measures-that-are-never-mixed)
2. [The four views](#2-the-four-views)
3. [Filters](#3-filters)
4. [What is counted](#4-what-is-counted)
5. [Where the data comes from](#5-where-the-data-comes-from)
6. [Narrator identity: the register](#6-narrator-identity-the-register)
7. [Ṭabaqa classifications](#7-ṭabaqa-classifications)
8. [Transmission levels](#8-transmission-levels)
9. [Supplementary lists: muʿallaq, munqaṭiʿ, mursal](#9-supplementary-lists-muʿallaq-munqaṭiʿ-mursal)
10. [Adding narration records and narrator profiles](#10-adding-narration-records-and-narrator-profiles)
11. [What stops publication, and what does not](#11-what-stops-publication-and-what-does-not)
12. [Running locally and testing](#12-running-locally-and-testing)
13. [Deployment and automatic updates](#13-deployment-and-automatic-updates)
14. [Open research](#14-open-research)

---

## 1. Two measures that are never mixed

| | Ṭabaqa | Transmission level |
|---|---|---|
| What it is | a biographical generation | the number of transmission steps from ʿĀʾisha |
| What it belongs to | a **person** | one **position in one recorded route** |
| Where it comes from | a quotation from the scheme's source, with entry number and page | the route as the record states it |
| Can one person have two? | no: one per scheme, and a disagreement is shown as *disputed* | yes: it differs from route to route |

The scheme in use is **Ibn Ḥajar's twelve ṭabaqāt** from the introduction of *Taqrīb al-Tahdhīb*. The same introduction lists twelve *marātib*, which are ranks of evaluation. They are a different list and the dashboard does not use them: a generation number says nothing about reliability.

A **transmission level** counts from ʿĀʾisha, who is level 0. The person who transmits from her in a route is level 1 in that route, and so on towards the compiler. It is never a shortest path through the whole collection.

A real example shows why the two must stay apart. Abū Muʿāwiya al-Ḍarīr (`N000005`) is in the ninth ṭabaqa. That never changes. His level does:

| Record | Route as recorded | His level |
|---|---|---|
| `MUS-1422b`, route 1 | Muslim → Yaḥyā ibn Yaḥyā → Abū Muʿāwiya → Hishām ibn ʿUrwa → ʿUrwa ibn al-Zubayr → ʿĀʾisha bint Abī Bakr | 3 |
| `MUS-1422d`, route 1 | Muslim → Yaḥyā ibn Yaḥyā → Abū Muʿāwiya → Sulaymān al-Aʿmash → Ibrāhīm → al-Aswad → ʿĀʾisha bint Abī Bakr | 4 |

Neither measure is ever worked out from the other, and neither is ever guessed. A narrator without a quoted classification has no ṭabaqa on the page, and a position in a route that does not record ʿĀʾisha has no level.

---

## 2. The four views

| View | What it shows |
|---|---|
| **Ṭabaqāt** (opens first) | The twelve generations as rows, each with the scheme's own Arabic definition and the narrators it holds. Below them stand the narrators who await a decision, those for whom the source states no generation, and the unresolved mentions. |
| **Narrators** | The register as a sortable table: ID, ṭabaqa, transmission levels route by route, teachers and students in this study, number of records, state of the research. |
| **Routes** | Every recorded route as a card, each position with its level. Breaks, citations, omitted links and reproduced routes are marked where they occur. You can pick one record or one narrator, read the routes level by level, and compare up to three routes side by side. |
| **Review** | Twelve queues of what still needs a decision, and the inventory of every file the build saw. |

Choosing a narrator anywhere opens the **profile**: the identity and its evidence, every written form, the classification with its quotation and a link to the page, the levels in each route, teachers and students, and the research from `narrators/`.

Everything that can be shared is in the address, in the form `#/<view>?<parameters>`. Copy the address, or use **Copy link**, and the recipient sees the same view, filters and open profile.

| Parameter | Used by | Meaning |
|---|---|---|
| `q` | every view | text search over name, Arabic, alias and ID |
| `g` | every view | generation number, or `u` for narrators without an assigned ṭabaqa |
| `lv` | every view | exact transmission level |
| `src` | every view | source collection, by narration prefix (`MUS`, `BUK`, …) |
| `ann` | every view | annotation type (`muallaq`, `munqati`, `mursal`), `any` or `none` |
| `st` | every view | state of the classification (`assigned`, `proposed`, `disputed`, `ambiguous`, `no-statement`, `no-entry`, `awaiting`) |
| `rs` | every view | state of the research (`researched`, `profile-empty`, `no-profile`) |
| `n` | every view | narrator ID of the open profile |
| `open` | Ṭabaqāt | rows that are open: generation numbers and states separated by commas, or `all` |
| `sort`, `dir`, `all` | Narrators | sort column, `desc` for descending, `all=1` to include register entries that are not counted |
| `rec`, `nar` | Routes | one narration ID, one narrator ID |
| `cmp` | Routes | up to three route keys to compare, separated by commas |
| `order` | Routes | `recorded` reads each chain compiler first; the default reads from ʿĀʾisha's side |
| `queue` | Review | the open queue |

Every list has **Export CSV** and **Export JSON**. An export contains exactly the rows on the page under the current filters, and the JSON names the dataset version and the filters it was made with.

---

## 3. Filters

One rule decides what every card, table, count and export contains. The filters fall into three groups according to what they describe:

| Scope | Filters | Describes |
|---|---|---|
| narrator | `q`, `g`, `st`, `rs` | the person |
| route | `src`, `ann` | one recorded route |
| position | `lv` | one position in one route |

**A narrator is kept** when the person's own attributes match and, if a route or position filter is active, the person stands in an independent route that matches (at that level, if a level is chosen).

**A route is kept** when its own attributes match and, if a narrator or position filter is active, it has a position that matches: a narrator with those attributes, at that level.

Some consequences are worth knowing:

* A level filter looks at exact levels only. A position whose level is a lower bound ("at least 3") never matches `lv=3`.
* A route that a record reproduces from another record is listed among the routes and labelled, but it places no narrator at a level. Only independent routes do.
* Unresolved mentions are not people. They have no ṭabaqa, classification or profile, so `g`, `st` and `rs` hide them. `q` searches their written form, and `src`, `ann` and `lv` apply through their route and position.
* A review item is kept when it concerns a matching narrator or a matching route. A text search is also satisfied by the item's own wording.
* A value the dataset does not know (a deleted source, a level beyond the highest) is ignored, and the page says which value it ignored.

The filter bar shows the number of narrators and routes that remain. The same rule is restated independently in the browser test (`dashboard/tests/browser/tabaqat.cjs`), which recomputes every count from the published dataset and compares it with the page and with the exports.

---

## 4. What is counted

| Unit | Definition |
|---|---|
| **Documentary record** | One narration file under `narrations/`. Nothing else is a record. |
| **Route** | One recorded chain of a record. A record with coupled narrators or several chain lines has several routes. |
| **Independent route** | A route the record transmits itself. A route that a record says it reproduces from another record is shown and labelled *reproduced*, and is not counted as independent evidence. |
| **Mention** | One name at one position of one route. |
| **Person** | One accepted identity of the register that has at least one resolved mention in the routes. |
| **Annotation** | One row of a supplementary list. It describes an existing record and is never a record itself. |

Three rules follow from these definitions and are tested on every build:

* Aliases never add people. However a name is written, the person is counted once.
* Unresolved mentions are counted as mentions and listed separately. They are never counted as people.
* Supplementary lists never change the number of records or routes.

---

## 5. Where the data comes from

`dashboard/config/collections.toml` lists the folders the build reads and the adapter that reads each one.

| Folder | Adapter | Role |
|---|---|---|
| `narrations/` | `narrations` | the narration records: the only source of records, routes and mentions |
| `narrators/` | `profiles` | one narrator profile per file, joined to the register by the ID in the file name |
| `muallaq/` | `annotation-table` | muʿallaq list |
| `muntaqi_reports/` | `annotation-table` | munqaṭiʿ list (the folder name is spelled this way in the repository; the list inside is headed *Munqaṭiʿ*) |
| `mursal_reports/` | `annotation-table` | mursal list |
| `master-pdfs/` | `reference` | kept for reference; listed in the inventory, not machine-read |

Folders are read recursively. A folder that is **not** listed is not read: its files appear in *Review → Files and formats* as "not configured", so a new folder can neither be ignored silently nor change a count silently.

Four configuration files hold the decisions that the research files do not state themselves:

| File | Holds |
|---|---|
| `dashboard/config/narrator_identities.toml` | the narrator register: who is who |
| `dashboard/config/tabaqat.toml` | the scheme, the quoted classifications, the recorded lookups and the anchor of the levels |
| `dashboard/config/collections.toml` | the folders, their adapters and the annotation types |
| `dashboard/config/sources.toml` | prefix aliases and title overrides of the hadith books |

The generator (`dashboard/scripts/generate_dashboard_data.py`) writes three datasets for this dashboard next to those of the isnād dashboard, and lists all of them in one `manifest.json`:

| Dataset | Content |
|---|---|
| `tabaqat.json` | scheme, narrators, routes with levels, records, annotations, unresolved mentions, metrics |
| `tabaqat_review.json` | review queues, candidate duplicates, file inventory, blocking errors |
| `tabaqat_profiles.json` | the parsed narrator profiles, loaded when a profile is first opened |

The output is deterministic: the same commit always produces the same files, and the dataset version is a hash of their content. Nothing of the machine that runs the build enters the data, and only the manifest records when the build ran.

One input lies outside the working tree. The growth chart of the isnād dashboard is read from the git history, so the build needs the whole history. A shallow clone holds only part of it: the chart then has fewer points, the data says so, and the dataset version differs from the published one. `git fetch --unshallow` completes the history.

---

## 6. Narrator identity: the register

`dashboard/config/narrator_identities.toml` is the only place where the dashboards learn that two differently written names denote one person. Both dashboards read it. Nothing is ever merged because two names look alike.

### How a mention is resolved

Every name at every position of every route is looked up in a fixed order. The first rule that applies decides.

1. **A narrator ID written in the narration file** next to the name, as in `Hishām (N000001)`. Square brackets and braces are read as well.
2. **A reviewed `[[mapping]]`** for that one occurrence.
3. **A record-scoped alias**: the form counts only in the records listed for it.
4. **A global alias**: the form counts everywhere, and must denote exactly one accepted person.

A mention is looked up through the forms that the record itself documents for it: the written form, a bracketed expansion, a parenthetical alternative name, the name at the same place in the record's numbered chain of transmission and, for the collector at the head of the chain, the record's Compiler field.

Comparison ignores spelling conventions only: letter case, the apostrophe glyphs, `b.` for `ibn`, and final *-a* / *-ah*. Diacritics are significant, so Ḥāmid and Ḥamīd are two names.

A mention that matches nothing stays **unresolved**. It is listed in *Review → Unresolved mentions* with the candidates the register offers, and it is never counted as a person. Candidates are suggestions. Similar spelling is not evidence.

### An entry

The entry of Abū Muʿāwiya al-Ḍarīr, abridged:

```toml
[[identity]]
id = "N000005"
name = "Abū Muʿāwiya al-Ḍarīr"
full_name = "Abū Muʿāwiya Muḥammad ibn Khāzim al-Ḍarīr"
arabic = "أبو معاوية محمد بن خازم الضرير"
arabic_aliases = ["أبو معاوية محمد بن خازم"]
status = "accepted"
basis = "profile"
aliases = ["Abū Muʿāwiya Muḥammad ibn Khāzim"]
evidence = "Narrator profile narrators/N000005-abu-muawiya-al-darir.md … The records give his name as …"
note = "A different narrator of the collection also bears the kunya Abū Muʿāwiya (N000029 …); the bare kunya is therefore record-scoped and never a global alias."
  [[identity.scoped]]
  forms = ["Abū Muʿāwiya"]
  records = ["MUS-1422b", "MUS-1422d", "NAS-3255"]
  status = "accepted"
  basis = "parallel-route"
  evidence = "In each of these records the bare kunya transmits from al-Aʿmash or from Hishām ibn ʿUrwa. Both routes are recorded with the full name in …"
```

| Field | Meaning |
|---|---|
| `id` | The permanent ID. `N000001`–`N099999` are the profile IDs used in `narrators/`; narrators without a profile are numbered from `N100001`. An ID is never re-used and never renumbered. |
| `name`, `full_name` | The preferred English form and the fuller form. Both are global aliases unless `name_is_alias = false`. |
| `arabic`, `arabic_aliases` | The preferred Arabic form and further recorded Arabic forms. They serve the search; they resolve nothing. |
| `status` | `accepted` (counted as a person), `proposed` (shown as a candidate, not counted) or `disputed`. `confirmed` is read as `accepted`. |
| `basis` | Why the identity is accepted: `profile` (a narrator profile in `narrators/`), `record` (the narration records document it themselves), `identical-name` (the same specific name form in every record), `parallel-route` (the same route is recorded elsewhere with the fuller name) or `editorial` (other reasoning). A record-scoped form identified on an editorial basis stays listed in *Review → Identifications to confirm*. |
| `aliases` | Global aliases. |
| `evidence` | The reasoning or the source. **An accepted alias or mapping without evidence is treated as proposed**: it resolves nothing and is listed in *Review → Identifications to confirm*. A placeholder such as `…` does not count as evidence. |
| `note` | Caveats and discrepancies between records. Shown in *Review → Editorial notes*. |
| `former_ids` | IDs that used to denote this person (see "Two IDs are one person" below). |

### The helper

```bash
python3 dashboard/scripts/suggest_register_entries.py                    # every unresolved mention
python3 dashboard/scripts/suggest_register_entries.py --record MTA-2042  # one record
python3 dashboard/scripts/suggest_register_entries.py --next-id          # the next free narrator ID
```

The helper writes nothing. For each unresolved form it prints where the form stands, who is recorded before and after it, the candidates with the reason each is offered, and a ready-to-paste stanza for each option. You decide who is meant, complete the evidence and paste one stanza into the register.

### Recipes

**A new written form of a person who is already registered, and the form is unambiguous.** Add it to that person's `aliases`. The build fails if the same form is an accepted global alias of two people.

**A short or shared form** (a bare kunya, a bare given name, a nisba). Never make it a global alias. Add an `[[identity.scoped]]` block under the person with the `forms`, the `records` in which the form means this person, a `basis` and the `evidence`. The same form can then be scoped to another person in other records.

**One particular occurrence.** When a form denotes two people inside one record, or a name is repeated in one route, map the occurrence:

```toml
[[mapping]]
record = "MSC-7376"
position = 7            # 1-based place in the Isnad Flow, compiler first
form = "ʿUrwa"          # optional check: the mapping only applies if this form stands there
id = "N000002"
status = "accepted"
evidence = "MSC-7376 as recorded: … Hishām ibn ʿUrwa → ʿUrwa → al-Zuhrī → ʿUrwa. Position 7 is the ʿUrwa from whom Hishām transmits."
```

For a record with several routes, add `route = "2"` (the record's route number) or the route key, which is the *Route key* column of the Routes export. A route key is derived from the names in the chain, so it stays the same when the routes of a record are re-ordered. If the chain is later edited so that the mapping points at nothing, the build stops and names the mapping.

**A person who is not registered yet.** Take the next free ID from the helper and add an `[[identity]]`. Use `status = "proposed"` if you are not sure the person is distinct from someone already registered; a proposed identity is listed as a candidate and is not counted.

**Two people who must never be merged.**

```toml
[[distinct]]
ids = ["N000005", "N000029"]
evidence = "Two narrators share the kunya Abū Muʿāwiya … Both transmit from Hishām ibn ʿUrwa."
```

**Two entries that may be one person, with nothing yet to decide it.**

```toml
[[possible_duplicate]]
ids = ["N100177", "N100178"]
note = "‘al-Ḥārith ibn Abī Usāma’ may be the nasab-to-grandfather form of ‘al-Ḥārith ibn Muḥammad ibn Abī Usāma’; the collection has no shared route that shows it. Not merged."
```

This merges nothing. The pair stays in *Review → Candidate duplicates* until evidence decides.

**Two IDs are one person.** Keep one ID. Move the aliases and scoped blocks of the other entry into it, add `former_ids = ["N1xxxxx"]` to the entry you keep, and delete the other entry. Mappings, classifications, lookups, rules and IDs written in narration files that still name the former ID are followed to the current one. The build stops if a former ID is still an active entry or is claimed by two entries.

**Writing the ID into the narration file.** A researcher who edits a narration record may write the ID next to the name, in the Isnad Flow line or in the numbered chain of transmission. It takes precedence over everything in the register. The build stops if the ID is unknown, if the flow and the chain list give different IDs for one mention, or if the ID contradicts an accepted mapping.

---

## 7. Ṭabaqa classifications

`dashboard/config/tabaqat.toml` holds the scheme and every classification. **A narrator has a ṭabaqa on the dashboard only where an `[[assertion]]` quotes the source.** The build never works a generation out from dates, teachers or the position in a chain, and a generation must never be entered from memory.

### The scheme

The `[[scheme]]` table names the work, its author and the text that was used, and quotes the definition of each of the twelve generations in Arabic. The English labels and glosses were written for this dashboard as reading aids; the Arabic is the source.

Two facts about the text are stated on the page and belong here as well:

* The digital text of the *Taqrīb* that was used (Quran Gallery Maktabah, book 8609, the text of al-Maktaba al-Shāmila) begins at printed page 75, inside Ibn Ḥajar's introduction, with the definition of the twelfth generation. The definitions of all twelve are therefore quoted from the reprint of the introduction in *Taḥrīr Taqrīb al-Tahdhīb*, vol. 1, p. 53 (the body text, not the editors' notes).
* The library records no edition, editor or publisher for either text. Entry numbers and pages are those of the digital text. Nothing about the edition has been supplied from elsewhere.

### An assertion

```toml
[[assertion]]
narrator = "N000001"
scheme = "taqrib"
tabaqa = 5
status = "accepted"
basis = "stated"
entry = "7302"
page = "573"
phrase = "من الخامسة"
quote = "٧٣٠٢- هشام ابن عروة ابن الزبير ابن العوام الأسدي ثقة فقيه ربما دلس من الخامسة مات سنة خمس أو ست وأربعين وله سبع وثمانون سنة ع"
url = "https://qurangallery.com/maktabah/book/8609/400#p499"
identification = "name-match"
verified = "2026-12-04"
```

| Field | Meaning |
|---|---|
| `narrator` | The narrator ID in the register. |
| `scheme` | The scheme ID. `taqrib` is the default. |
| `tabaqa` | The generation number the entry states. |
| `status` | `accepted`: the wording was checked against the source and the entry certainly belongs to this narrator. `proposed`: the wording was checked, but the entry was chosen among namesakes and awaits confirmation. `disputed`: the source prints more than one reading, or sources disagree. `rejected`: kept for the record, not used. |
| `basis` | `stated`: the entry names the generation. `definition`: the entry calls the person a Companion and prints no number; the scheme defines the Companions as its first generation. |
| `entry`, `page` | Entry number and printed page in the text used. |
| `quote` | The entry, copied exactly from the source, including any brackets it prints. |
| `phrase` | The words of the quotation that state the generation. They must occur in `quote`. |
| `url` | A link to the page. |
| `identification` | `name-match`: the entry matches the recorded name. `documented`: namesakes exist and the repository's own research settles which is meant. `context`: namesakes exist and the entry was chosen by teachers, students, city or dates in this collection. |
| `verified` | The date the quotation was compared with the source. |
| `note` | Anything a reader needs to judge the entry: namesakes that were excluded, a kunya that differs, a second reading. |
| `complete` | Set `complete = false` if the end of the entry could not be captured. The classification stands and the entry is listed for review. |

Only an **accepted** assertion gives the narrator a ṭabaqa. A proposed one is shown on the profile as a proposal and the narrator counts as *awaiting classification*.

### A lookup without a result

A search that did not produce a classification is recorded too, so that nobody repeats it and the page can say why a narrator has no generation.

```toml
[[lookup]]
narrator = "N000018"
scheme = "taqrib"
result = "no-entry"
searched = "2026-12-04"
queries = ["إبراهيم ابن الحسين"]
note = "No entry beginning «إبراهيم ابن الحسين» in book 8609; later than the Six Books' narrators."
```

| `result` | Meaning | Extra fields |
|---|---|---|
| `no-entry` | The work has no entry for the narrator. | `queries`, `note` |
| `no-statement` | The entry exists and states no generation. | `entry`, `page`, `quote`, `url` |
| `ambiguous` | Several entries could be meant and none was chosen. | one `[[lookup.candidate]]` per entry, each with `entry`, `page`, `quote`, `url` |

### Recipes

**Classify a narrator.**

1. Find the narrator's entry in the scheme's source. Read the whole entry, and check that the name, kunya and nisba agree with what the records and the profile say about the person.
2. Copy the entry exactly into `quote`. Put the words that state the generation into `phrase`.
3. Fill in `entry`, `page`, `url`, `identification` and today's date in `verified`.
4. If the entry was the only possible one, set `status = "accepted"`. If you chose it among namesakes, set `status = "proposed"` and say in `note` how you chose.
5. Delete the narrator's `[[lookup]]`, if there is one.

**Confirm a proposal.** Check the quoted entry against the narrator's teachers and students in this collection. Then change `proposed` to `accepted`.

**Settle a disputed reading.** Both readings are recorded as two assertions with `status = "disputed"`. Compare a printed edition, then mark one `accepted` and the other `rejected`, and say in `note` which edition decided it.

**Record a search that found nothing.** Add a `[[lookup]]` with the queries you tried.

**Add another scheme.** Add a second `[[scheme]]` with its own `id` and its own `[[scheme.tabaqa]]` definitions, and give its assertions and lookups that `scheme`. The scheme marked `default = true` is the one the dashboard shows: it fills the Ṭabaqāt view, the filters, the counts and the exports. A narrator's statements in another scheme appear on the profile under that scheme's own name and with its own definitions. They never change the ṭabaqa shown, and two schemes that give one narrator different numbers do not contradict each other.

### What the build checks

These faults stop publication:

* An accepted assertion without a quotation, without an entry number or page, or with a `phrase` that does not occur in the quotation.
* For `basis = "stated"`, a phrase whose Arabic wording does not name the generation given in `tabaqa`. `من الخامسة` with `tabaqa = 4` stops the build.
* For `basis = "definition"`, a phrase that does not call the narrator a Companion, or a generation other than the one the scheme defines as the Companions.
* Two accepted generations for one narrator in one scheme.
* A generation the scheme does not define, a scheme that does not exist, or a narrator ID that is not in the register.

These are listed for review and stop nothing:

* The same faults of sourcing in an assertion that is only **proposed**.
* A quotation that prints a second generation in square brackets beside the one recorded. The second reading must be recorded as a second assertion, and both stay `disputed` until a printed edition decides.
* An assertion for an identity that the register has not accepted.

---

## 8. Transmission levels

Levels need no entry anywhere. They are computed from each route as the record states it. The only setting is the anchor in `tabaqat.toml`:

```toml
[levels]
anchor = "N100001"      # ʿĀʾisha: level 0 of every route
```

The rules are conservative. Nothing is inferred that the route does not record.

* **A route has levels only if it records ʿĀʾisha.** Levels are counted from the mention that the register resolves to her. Her name is never supplied where the route does not record it. A route that ends at ʿUrwa, for example, is shown as *not anchored* and none of its positions has a level.
* **Every named transmitter and every single unnamed transmitter is one step.** "A man of Quraysh" counts as a step although he is not a person in the register.
* **A placeholder for omitted transmitters stops exact counting.** The number of omitted links is unknown, so the positions on the compiler's side of it keep a lower bound ("at least 4") and say why.
* **A citation is not a transmission.** Where a record gives "X cites Y", the positions on the compiler's side of the citation have no level.
* **A break marked by a supplementary list stops exact counting** at the marked edge. The positions between the break and ʿĀʾisha keep their exact levels; those beyond it keep a lower bound.
* **A reproduced route is levelled for display only.** It places no narrator at a level in the counts.
* **A name recorded twice in one route is kept twice.** Each position has its own level, and the route is listed in *Review → Broken and incomplete routes*.

Each route has one of three states:

| State | Meaning |
|---|---|
| `exact` | ʿĀʾisha is recorded and every position has an exact level. |
| `partial` | ʿĀʾisha is recorded, but a gap, citation or break leaves some positions without an exact level. |
| `unanchored` | The route does not record ʿĀʾisha. No position has a level. |

Each position carries the reason for its state, and the route card shows it:

| Status of a position | Meaning |
|---|---|
| `anchor` | ʿĀʾisha, level 0 |
| `exact` | exact level in this route |
| `beyond-gap` | omitted transmitters of unknown number lie between this position and ʿĀʾisha |
| `beyond-break` | a supplementary list marks a break between this position and ʿĀʾisha |
| `beyond-citation` | a citation, not a transmission, links this position to the chain |
| `unanchored` | the recorded route does not end at ʿĀʾisha |
| `source-side` | the position stands beyond ʿĀʾisha in the recorded route |
| `placeholder` | not a transmitter |

---

## 9. Supplementary lists: muʿallaq, munqaṭiʿ, mursal

A supplementary list is a Markdown table whose **first column is headed "Narration ID"**. Each row is an annotation on an existing narration record. It is joined to the record by its ID and is never counted as a new report.

```markdown
| Narration ID | Where the break is | Evidence |
|---|---|---|
| TKK-1445 | Hishām ibn ʿUrwa → ʿĀʾisha. … | … |
| MKB-69 | Second route: ʿUmar ibn Muḥammad ibn al-Ḥasan → Sufyān al-Thawrī. … | … |
```

### How a row finds its place

The second column locates the annotation. What it must contain depends on the `locator` of the annotation type:

| `locator` | The second column | Where the annotation goes |
|---|---|---|
| `edge` | names an edge, `A → B`, in its first sentence | on that edge of every route of the record in which `A` is followed by `B` |
| `terminal` | says where the chain stops, with the words `Ends at X` | on the routes whose last named transmitter is `X` |
| `record` | anything | on the record as a whole |

The names are found **by the names themselves**: first through the register, then by the written forms. A route number is never used to place an annotation, so re-ordering or re-numbering the routes of a record does not move it. An opening such as `First route:` or `Second route:` is read as a hint and is cross-checked against the place the names were found; a disagreement is listed for review.

A few details of the edge format:

* The citing author of a muʿallaq report is often not part of the recorded flow. The edge is then placed before the first recorded transmitter.
* `A and B → C` names two coupled narrators on one side.
* Text in parentheses or guillemets is ignored when the names are read, and so is everything after the first sentence.

A row whose record does not exist, or whose edge cannot be found in any route, is kept and listed in *Review → Supplementary annotations*. It is not guessed, and it never creates a link that the record does not state.

### What an annotation does

Each annotation type has an `effect`:

| `effect` | Meaning | Used by |
|---|---|---|
| `break` | The marked edge is not an established transmission. Exact levels stop there. | muʿallaq, munqaṭiʿ |
| `label` | The route or record is labelled. Levels are unaffected. | mursal |

### Recipes

**Add a row to an existing list.** Add a table row with the narration ID in the first column and the edge or the end of the chain in the second, in the wording described above. The next build attaches it.

**Add a new list.** Create the folder and the table, then describe both in `dashboard/config/collections.toml`:

```toml
[[collection]]
id = "mudallas"
path = "mudallas_reports"
adapter = "annotation-table"
annotation_type = "mudallas"
label = "Reports with tadlīs"

[annotation_type.mudallas]
label = "Tadlīs"
effect = "label"        # or "break"
locator = "edge"        # or "terminal" / "record"
description = "One sentence that the dashboard shows as the definition."
```

The new type then appears in the annotation filter, on the route cards and in the exports without any change to the code.

---

## 10. Adding narration records and narrator profiles

**A narration record.** Add the Markdown file under `narrations/` in the format the collection already uses (see `dashboard/README.md`, *Counting methodology*). The next build parses it, resolves its names and computes its levels. Names the register does not know appear in *Review → Unresolved mentions*; run the helper for the record and add the entries.

**A narrator profile.** Add one file per narrator under `narrators/`, with a file name that **begins with the narrator ID**, for example `N000031-<name>.md`. The profile is joined to the register by that ID. Both layouts in use are read: the structured plain-text layout with numbered entries (`N000001-E001 — Critic`) and the Markdown prose layout with footnotes. An empty file is a profile that has been opened and not yet written: the narrator is shown as *profile opened, research not yet written*.

The scholars named inside a profile are text only. A critic who is quoted in a profile never becomes a narrator of the collection.

A profile is listed for review when its file name carries no narrator ID, when the ID is not in the register, when the narrator does not occur in any route, or when the number of entries it declares differs from the number found. Two profile files with the same ID stop publication.

**Nothing in `narrations/`, `narrators/` or the supplementary lists is ever modified by the build.**

---

## 11. What stops publication, and what does not

The rule is simple. **An error that would change who is counted as whom stops publication. Unfinished research never does.**

When the build stops, the generator prints the reason, exits with status 1 and writes nothing. The workflow run fails, nothing is deployed, and the last good site stays online.

| Stops publication | Example of the message |
|---|---|
| One ID used by two register entries | `Narrator ID N100050 is used by two register identities …` |
| A name form accepted as a global alias of two people | `Name form 'X' is an accepted global alias of both N… and N… . A global alias must denote exactly one person; scope it to records or resolve the conflict.` |
| A form accepted for two people in one record | `In record MUS-1422b the form 'X' is an accepted alias of both …` |
| Two accepted mappings that give one mention to different people | `… accepted mappings assign this mention to different narrators` |
| A mapping, rule, classification, lookup or anchor that names an ID the register does not have | `… refers to narrator ID N999999, which is not in the register.` |
| A mapping whose record or mention no longer exists | `Register mapping for … no longer matches any mention in that record` |
| An ID written in a narration file that is unknown, that differs between the Isnad Flow and the chain list, or that contradicts an accepted mapping | `… the narrator ID N… written in the Isnad Flow is not in the register.` |
| A former ID that is still an active entry, or is claimed by two entries | `N… lists N… as a former ID, but N… is still an active identity` |
| An accepted classification that does not quote its source, or whose wording names another generation | `… An accepted classification must quote its source.` |
| Two accepted generations for one narrator in one scheme | `… has accepted assertions for different ṭabaqāt of scheme 'taqrib'` |
| A malformed or duplicate scheme or collection entry | `Scheme 'taqrib' is defined twice.` |
| Two profile files with one narrator ID | reported with both paths |
| Generated data that contradicts itself (a bug in the generator) | `tabaqat: generation rows do not sum to the assigned narrators` |

Everything else is research in progress. It is published, counted honestly and listed in the **Review** view:

| Queue | What it lists |
|---|---|
| Unresolved mentions | names the register does not resolve, with candidates |
| Candidate duplicates | pairs of entries whose names could denote one person |
| Identifications to confirm | proposed identities, proposed or editorial scoped forms, entries without evidence |
| Conflicting mappings and classifications | disputed readings and conflicts |
| Ṭabaqa classification | narrators with a proposed, undecided or missing classification |
| Generation order along routes | a student of an earlier generation than the teacher, or neighbours five or more generations apart; a prompt to re-read the route, not a ruling on it |
| Broken and incomplete routes | routes without ʿĀʾisha, with a gap, citation or break, with a repeated name, or reproduced from another record |
| Supplementary annotations | rows that could not be placed, or were placed on the whole record |
| Files and formats | files that were not read, and folders that are not configured |
| Narrator profiles | profiles without an ID, without research, or without an occurrence |
| Editorial notes and name discrepancies | the notes of the register and the people kept distinct |

The **Blocking errors** queue is empty on every published site, because a build with a blocking error is never published.

---

## 12. Running locally and testing

Python 3.11 or newer is all the build needs. Node.js and Playwright are needed for the browser tests only.

```bash
python3 dashboard/scripts/generate_dashboard_data.py
```

This reads the repository and writes `dashboard/data/*.json` for both dashboards. The folder is ignored by git: generated data is never committed. The last line of the report gives the dataset version. For one commit it is the version the published site shows, provided the clone has the whole history (see section 5).

```bash
python3 -m http.server 8000 --directory dashboard
```

The isnād dashboard is then at <http://localhost:8000/> and the Ṭabaqāt dashboard at <http://localhost:8000/tabaqat/>. The pages must be served over HTTP; opening the files directly does not work.

```bash
python3 dashboard/scripts/generate_dashboard_data.py --check
```

This validates without writing anything and exits with status 1 if the build would stop. Run it after every change to the register or the classifications.

```bash
python3 -m unittest discover -s dashboard/tests -p "test_*.py"
```

The unit and acceptance tests. They build small temporary repositories; the real data is only read.

```bash
python3 dashboard/scripts/build_site.py --out dashboard/_site/jarh
```

This regenerates the data and assembles the site as it is published, with both entry points and versioned assets. The build fails on a broken local reference.

```bash
python3 -m http.server 8080 --directory dashboard/_site
```

```bash
node dashboard/tests/browser/browser.cjs http://127.0.0.1:8080/jarh/
```

```bash
node dashboard/tests/browser/tabaqat.cjs http://127.0.0.1:8080/jarh/
```

The two browser suites, run against the site served under `/jarh/` exactly as on GitHub Pages. Install Playwright first, as the workflow does:

```bash
npm install --no-save --no-audit --no-fund --prefix dashboard/tests/browser playwright@1.63.0
```

```bash
(cd dashboard/tests/browser && npx playwright install chromium)
```

Both suites also run against the unbuilt folder (`http://localhost:8000/`). A second argument names a folder for screenshots.

### What the tests cover

| File | Covers |
|---|---|
| `test_tabaqat_identity.py` | one person = one ID; the resolution order; aliases never add people; nothing merges by resemblance; conflicts and dangling references stop publication |
| `test_tabaqat_schemes.py` | a generation is only ever a quoted statement; wording must name the generation; proposed, disputed and rejected statements; a second scheme |
| `test_tabaqat_levels.py` | levels are counted inside one route; gaps, citations and breaks; no ʿĀʾisha is supplied; reproduced routes; repeated names |
| `test_tabaqat_inputs.py` | supplementary lists, their placement and their stability under re-ordering; profiles; the file inventory; new folders |
| `test_tabaqat_datasets.py` | deterministic output; regeneration after additions, changes and deletions; validation before anything is written; a console that cannot show the names does not stop a tool |
| `test_history.py` | commit dates and the growth chart are the same whichever version of git built them; shallow clones are reported |
| `test_tabaqat_repository.py` | the named cases of the real collection, read-only: `MUS-1422b` and `MUS-1422d`, `BUK-3896`, `TKK-1445`, `MSC-7376`, `MKM-3129`, `DUQ-1748`, `MKB-69` |
| `tests/browser/tabaqat.cjs` | the published site in a real browser, desktop and mobile: nested paths, deep links, reload, every filter against the dataset, exports, the route cards, keyboard use, Arabic markup, failure states |
| `test_deduplication.py`, `test_updates.py`, `test_parsing.py`, `test_repository_data.py`, `tests/browser/browser.cjs` | the isnād dashboard, unchanged in purpose |

A test of the real collection first reads its premise from the source file. If a record has been edited so that the premise no longer holds, the case is skipped with a message. Research edits never fail the build.

No research figure is written into the browser test. It works every expected number out from the published dataset and compares it with the page and the exports.

---

## 13. Deployment and automatic updates

One workflow, `.github/workflows/dashboard.yml`, builds and publishes both dashboards as one site.

```
any change on the default branch ─► GitHub Actions
   1. checks out the repository
   2. runs the unit and acceptance tests
   3. generates and validates the data of both dashboards
   4. builds the site: the isnād dashboard at the root, the Ṭabaqāt dashboard in tabaqat/
   5. serves the site under /jarh/ and runs both browser suites
   6. deploys it ─► the same two addresses now show the new data
```

* **The triggers are deliberately broad.** Every push to the default branch rebuilds, whatever folder it touches. A list of paths could only make the site miss a change, for example in a folder added later.
* **Nothing is deployed unless every step passes.** If a test fails or the data is inconsistent, the previous deployment stays online. The run log and the job summary say what failed.
* **Pull requests are built and tested, never deployed.**
* **Runs on the default branch are queued, not cancelled**, and the deploy job skips itself when a newer commit exists. An older dataset can never replace a newer one.
* **No server and no key.** The site is static files. Search and filters run in the browser.
* **A page left open notices a new deployment.** When you return to the tab after five minutes or more, the page checks the manifest and offers to load the newer dataset.
* **Publication of a private repository is still gated.** The deploy job publishes a private repository only if the repository variable `DASHBOARD_ALLOW_PAGES_DEPLOY` is `true`. See `dashboard/README.md`, *Deployment and privacy*.

Every page shows when its dataset was generated, the commit it came from and the dataset version.

---

## 14. Open research

The figures below describe the collection on 4 December 2026. The dashboard itself always shows the current state: open **Review** for the lists.

**Not every narrator is resolved, and not every narrator is classified.**

| | Count |
|---|---:|
| Identified narrators (accepted identity, at least one resolved mention) | 313 |
| Narrator mentions resolved / unresolved | 1,404 / 16 |
| Narrators with a ṭabaqa quoted from the *Taqrīb* | 150 |
| Narrators awaiting a decision (24 proposed, 5 undecided among namesakes, 1 disputed reading) | 30 |
| Narrators for whom the *Taqrīb* gives no generation (127 without an entry, 6 whose entry states none) | 133 |
| Recorded routes: exact levels / exact up to a break or gap / not anchored at ʿĀʾisha | 146 / 13 / 54 |
| Narrator profiles: with research / empty | 28 / 2 |

What this means in practice:

* **16 mentions are unresolved.** They are short or common forms such as *Sufyān*, *Abū Kurayb*, *Hannād*, *Ibn Numayr* or *Muḥammad ibn Isḥāq*, in records where nothing in the collection yet shows who is meant. Each is listed with the candidates the register offers, and none is counted as a person.
* **24 classifications are proposals.** The quoted entry was checked, but it was chosen among namesakes. Each needs a reader who compares the entry with the narrator's teachers and students.
* **One reading is disputed.** The entry of ʿAbd al-Malik ibn ʿUmayr (`N000013`) prints «من الرابعة [الثالثة]» in the text used. A printed edition has to decide between 4 and 3.
* **127 narrators have no entry in the *Taqrīb* under their recorded name.** Many are compilers and transmitters of a later period than the scheme describes: its twelfth generation closes with the teachers of the six Imams. Each lookup records the searches that were run. Classifying these narrators needs another scheme and another source, and nothing has been inferred for them.
* **54 routes, in 46 records, do not record ʿĀʾisha.** Their last recorded name is someone else, most often ʿUrwa ibn al-Zubayr (18 routes), and three end with an unnamed source or with descriptive text. No position in them has a level. The mursal list has 41 rows, one per record.
* **Both texts lack edition data.** The library records no edition, editor or publisher for the *Taqrīb* text or for *Taḥrīr Taqrīb al-Tahdhīb*. Entry numbers and pages should be compared with a printed edition before they are cited in print.
* **The PDF files in `master-pdfs/` are not machine-read.**
