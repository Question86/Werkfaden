+++
schema = "kairos-context/v1"
id = "KAIROS_FRAMEWORK_BOOTSTRAP"
type = "documentation"
revision = 5
state = "active"
authority = "operating_contract"
workspace = "KAIROS_FRAMEWORK"
route = "KAIROS_FRAMEWORK/KAIROS_FRAMEWORK_BOOTSTRAP"
updated_at = "2026-10-30T21:06:00Z"
capsule = "Defines the pre-project bootstrap search: an agent can query hash-verified KAIROS rules before any project workspace or project database exists."
claim_boundary = "This framework source owns the procedure and rules it states; it does not prove live project state, project outcomes, or facts outside its declared scope."
entities = ["KAIROS", "KAIROS_FRAMEWORK_BOOTSTRAP", "scripts/build_framework_index.py"]
facets = ["bootstrap", "framework-search", "retrieval", "onboarding", "index-build", "declared-search-contracts"]
criteria = []
does_not_answer = ["live project state", "project-specific execution outcome"]
distribution_role = "current_authority"

[[answers]]
intent = "framework_search"
question = "How do I query KAIROS rules before a project workspace exists?"
target = "s-before-project-intake"

[[answers]]
intent = "framework_search"
question = "How does framework bootstrap hand off into a project?"
target = "s-handoff-into-a-project"

[[answers]]
intent = "framework_search"
question = "What is the difference between framework search and project search?"
target = "s-framework-search-versus-project-search"

[[answers]]
intent = "onboarding"
question = "Where does framework bootstrap hand off to universal project onboarding?"
target = "s-handoff-into-a-project"

[[answers]]
intent = "validation"
question = "How are framework search contracts validated during index construction?"
target = "s-authority-boundary"

[refs]
rules = "[ref:AGENTS.md#s-mandatory-context-loop|id:KAIROS_FRAMEWORK_RULES|v:6|rel:requires|tags:rules,bootstrap|src:framework]"
search = "[ref:kairos/kairos_harness/docs/SEARCH_INDEX.md#s-kairos-search-query|id:KAIROS_SEARCH_INDEX|v:2|rel:requires|tags:search,retrieval|src:framework]"
kickstart = "[ref:docs/PROJECT_KICKSTART.md#s-universal-auto-intake|id:KAIROS_PROJECT_KICKSTART|v:3|rel:next|tags:kickstart,auto|src:framework]"
onboarding = "[ref:docs/UNIVERSAL_ONBOARDING.md#s-cold-onboarding|id:KAIROS_UNIVERSAL_ONBOARDING|v:2|rel:next|tags:onboarding,universal|src:framework]"

[[search_contract]]
query = "How do I query KAIROS rules before a project workspace exists?"
expected = "KAIROS_FRAMEWORK_BOOTSTRAP#s-before-project-intake"
required_top_k = 1

[[search_contract]]
query = "How are framework search contracts validated during index construction?"
expected = "KAIROS_FRAMEWORK_BOOTSTRAP#s-authority-boundary"
required_top_k = 1
+++
# Framework bootstrap retrieval

## CONTEXT INDEX

- [Overview](#s-overview)
- [Before project intake](#s-before-project-intake)
- [Framework search versus project search](#s-framework-search-versus-project-search)
- [Bootstrap query set](#s-bootstrap-query-set)
- [Authority boundary](#s-authority-boundary)
- [Handoff into a project](#s-handoff-into-a-project)

<a id="s-overview"></a>
## Overview

> Capsule: KAIROS carries an immutable, hash-verified framework knowledge projection so an agent can ask how the framework must be used before any project workspace, goal, task, runtime state, or project database exists. The framework Markdown remains

KAIROS carries an immutable, hash-verified framework knowledge projection so an agent can ask how the framework must be used before any project workspace, goal, task, runtime state, or project database exists. The framework Markdown remains authoritative; the bundled SQLite file is only a derived search projection.

<a id="s-before-project-intake"></a>
## Before project intake

> Capsule: Install the harness from kairos/kairos_harness, then use the ordinary kairos search command without --workspace to query framework rules. This path creates no project state and writes no retrieval trace.

From an unpacked source release, no installation is required: run `python kairos_cli.py search "<question>"` from the release root. The wrapper delegates to the bundled harness and queries framework rules without `--workspace`. If the harness is installed from `kairos/kairos_harness`, the equivalent console command is `kairos search "<question>"`. Both paths create no project state and write no retrieval trace.

Example:

```text
python kairos_cli.py search "How do I start a real project with KAIROS?"
python kairos_cli.py search "What owns translation-unit membership?"
python kairos_cli.py search "When is authority migration required?"
```

The returned paths point back to the authoritative framework Markdown sections.

<a id="s-framework-search-versus-project-search"></a>
## Framework search versus project search

> Capsule: A search without --workspace uses only the immutable framework corpus. A search with --workspace <path> uses the mutable project corpus and its normal freshness/governance boundary. Keeping the two projections separate prevents framework ru

A search without `--workspace` uses only the immutable framework corpus. A search with `--workspace <path>` uses the mutable project corpus and its normal freshness/governance boundary. Keeping the two projections separate prevents framework rules from being copied into every project database or being mistaken for project evidence.

<a id="s-bootstrap-query-set"></a>
## Bootstrap query set

> Capsule: Use question-shaped queries rather than asking the model to reconstruct rules from directory layout. Useful first questions include how project intent is established, what the compiler owns, how source inspection is permitted, how the Works

Use question-shaped queries rather than asking the model to reconstruct rules from directory layout. For a new codebase, ask `How do I onboard an arbitrary existing codebase into KAIROS?`, then ask `After KAIROS seals a project, what is allowed to modify source code or Markdown?`. The returned universal onboarding contract supplies `detect`, `--auto`, the C-family compiler boundary, clone-before-risk, ordinary Workshop mutation and source-set transactions.

<a id="s-authority-boundary"></a>
## Authority boundary

> Capsule: Framework search binds source claims by hash. The canonical builder checks all declared contracts with final ranked search before publication; runtime bundle verification checks exact bytes.

Framework search routes inspection; it does not create truth. Each result retains the owning Markdown document, section, authority, claim boundary, and content hash. The framework database is verified against a manifest of admitted source documents before a bootstrap query is served.

The canonical index builder checks every admitted source and generated-router `search_contract` against the complete staged corpus using the ordinary ranked search. This final check is separate from incremental promotion checks and the curated gold queries. A failed declared expectation stops the build before output database or manifest replacement. Successful manifests record declared results separately from gold results. Templates remain catalogued render inputs rather than invented project documents. Runtime bundle hash verification binds these exact built bytes; it does not independently repeat every ranked query or prove project readiness.

Use `python scripts/build_framework_index.py --verify-determinism` only in an explicitly owned isolated source candidate. In a sealed framework workspace, use regular Workshop preparation, which runs the canonical builder on its isolated transaction candidate. Do not overwrite a live governed bundle with this script.

<a id="s-handoff-into-a-project"></a>
## Handoff into a project

> Capsule: After the Human goal is converted into a reviewed kairos-project-kickoff/v1 contract, project intake may create a fresh project workspace and project database from compiler evidence. From that point, project questions use kairos search --wo

After framework search retrieves the universal onboarding contract, first obtain and review the Human `kairos-project-kickoff/v1` contract, then run read-only `kickstart detect <project>`. Run `kickstart init --auto` only with current explicit authorization for that reviewed contract. Static ecosystems use bounded exact source membership; C/C++/CUDA remains compiler-backed. Intake observes the original project read-only, creates the initial KAIROS/Workshop baseline, and returns `VERIFIED_PENDING_SEAL`. The agent then seals through Workshop. From that point, project questions use `kairos search --workspace <path> ...`; framework-rule questions remain available through the workspace-free search path, and all governed mutations go through Workshop transactions.

Framework self-maintenance may explicitly bind the optional native framework-document authority.
That binds exact framework Markdown and its bundled index to Workshop transactions; it does
not import those artifacts into a consumer project database. Use the current procedure in
[Framework document authority](WORKSHOP.md#s-framework-document-authority).
