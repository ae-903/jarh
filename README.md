# jarh

## [View Live Isnād Research Dashboard](https://ae-903.github.io/jarh/)

Interactive statistics, unique-isnād analysis and the global transmission network, regenerated automatically from `narrations/` on every update. Just click the link; nothing needs to be installed. (Deployment is switched on by the repository owner; see [dashboard/README.md](dashboard/README.md#deployment-and-privacy).)

## [View Live Ṭabaqāt Dashboard](https://ae-903.github.io/jarh/tabaqat/)

The identified narrators, each under one permanent ID; the generation (ṭabaqa) quoted for each from *Taqrīb al-Tahdhīb* where the work gives one; and each narrator's distance from ʿĀʾisha in every recorded route. It is regenerated automatically from the narration records, the narrator profiles and the muʿallaq, munqaṭiʿ and mursal lists whenever the repository changes, and it lists what is still unresolved. How to add names, classifications and research: [dashboard/docs/TABAQAT.md](dashboard/docs/TABAQAT.md).

### Purpose of the repository

The idea behind using GitHub is to create a shared research brain specifically for our project investigating the narrations concerning the age of Aisha.

Rather than manually uploading dozens of documents into Claude and overloading its context window, we give it access to a structured research database that it can navigate as needed.

Once we integrate this with Claude Code, Claude will be able to search our entire repository and selectively retrieve the relevant narrations, narrators and criticisms depending on what we ask it, without needing to load all our research into every conversation.

For example, we could provide Claude with an isnād for one of the age of Aisha narrations, and it could locate the relevant narrator profiles, cross-reference the recorded jarḥ, examine transmission-specific criticisms and produce an analysis grounded in our accumulated research, complete with bibliographical references.

Essentially, **GitHub becomes our collective long-term research memory, whilst Claude becomes the research assistant capable of navigating, cross-referencing and analysing that information without needing to load the entire database into every conversation.**

### Structure of the repository

The repository is organised around two main components: **narrator research profiles** and **individual narration records**.

**1. Narrator research profiles**

Each narrator involved in the relevant transmission chains has their own dedicated Markdown file containing all the jarḥ, research summaries, transmission-specific criticisms and full bibliographical references.

Each narrator has a **unique narrator ID**, allowing us to identify and reference them consistently throughout the repository. Individual jarḥ and research entries also have their own unique IDs.

**2. Narrations directory**

We also have a dedicated **narrations directory**, organised by the hadith compilations in which narrations concerning the age of Aisha appear. These include compilations from the **Sunni, Ibadi, Zaydi and Twelver Shia** traditions.

Each individual narration within these compilations has its own separate Markdown file. For example, if there are ten relevant narrations in Ṣaḥīḥ al-Bukhārī, we have ten separate Markdown files, one for each narration.

Every narration also has its own **unique narration ID**, allowing us to identify, retrieve and cross-reference individual reports, including similar narrations appearing in different compilations or through different transmission chains.

This structure allows us to preserve each narration as a distinct record while examining the relationships between different narrations and their transmitters.

### Future implementation: linking narrations and narrators

An important feature we would like to implement is associated narrator profiles, i.e. **direct cross-referencing between every narration and the individual narrators appearing in its isnād**.

Ideally, each narration Markdown file would contain a dedicated section listing the narrators in its transmission chain, together with their unique narrator IDs and direct links to their corresponding narrator research files.

We would also like this relationship to work in reverse, so that **each narrator's Markdown file links to all the narrations and isnāds in which that narrator appears**.

For example, if a particular narrator appears in fifteen transmission chains across different hadith compilations, we should be able to open their research profile and immediately identify all fifteen narrations, with links to their corresponding Markdown files and unique narration IDs.

We need to explore whether this process can be automated using Claude Code once the initial entries have been created.

One possibility is that Claude could examine the isnād in each narration Markdown file, identify the individual narrators against our existing narrator profiles, and automatically update the narration file with references to their corresponding narrator research files and unique IDs.

It could then update each narrator profile with references to all the narration IDs and isnāds in which that narrator appears.

Ideally, this could become a repeatable process whenever new narrations or narrator profiles are added, with manual verification where narrator identification is uncertain.

This would turn our repository from a collection of separate research documents into an **interconnected research database**, allowing us to navigate directly between narrations, transmission chains, narrators and their associated critical research.

### Collaborative research and version control

Whenever either of us discovers new jarḥ, adds a narration or corrects a reference, we update the same central repository.

Every committed change is tracked, so we can see who changed what, when they changed it, and restore previous versions if necessary. Claude can then access the latest research once its local repository is synchronised.

The repository is private, so our research isn't publicly accessible.

### Long-term research potential

Eventually, we could have dozens of narrators, hundreds of individual jarḥ entries and a substantial collection of narrations from Sunni, Ibadi, Zaydi and Twelver Shia hadith compilations.

This would allow us to systematically analyse the different transmission routes of the age of Aisha narrations, identify common narrators, examine potential weaknesses, evaluate counterarguments and develop properly referenced academic arguments.

For example, we could ask Claude to identify every narration containing a particular narrator, retrieve the criticisms recorded against that narrator, examine the different transmission routes in which they appear and assess the implications of those criticisms.

We could also compare isnāds across different compilations and traditions, investigate whether apparently independent narrations converge on particular transmitters, and identify recurring patterns in the transmission of these reports.

The aim is to build a research system that becomes increasingly useful as more material is added, while allowing Claude to retrieve and analyse only the information relevant to a particular question, rather than repeatedly loading the entire research database into its context window.
