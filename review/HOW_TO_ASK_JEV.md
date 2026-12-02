+++
schema = "kairos-context/v1"
id = "KAIROS_REVIEW_METHOD_ENTRY"
type = "documentation"
revision = 2
state = "active"
authority = "operating_contract"
workspace = "KAIROS_FRAMEWORK"
route = "KAIROS_FRAMEWORK/KAIROS_REVIEW_METHOD_ENTRY"
updated_at = "2026-11-07T10:06:40Z"
capsule = "Searchable JEV alias to the single canonical method with all 28 source rules, change obligations and question-set adequacy."
claim_boundary = "This alias adds no second review rule or provider approval; the referenced canonical method owns the method."
entities = ["KAIROS", "KAIROS_REVIEW_METHOD_ENTRY"]
facets = ["framework-documentation", "navigation", "jev", "review-procedure"]
criteria = []
does_not_answer = ["live project state", "unverified current release acceptance"]
distribution_role = "navigation"
origin_commit = "6d8d498c62c411ecad9c49e1ab41e2a72b724e56"
origin_source_sha256 = "497b3e3c002c24c88f37f4a18efc3043eb0c7db2ad7c576b5b0d166853ecb3a3"
template_source = "kairos/kairos_harness/kairos/templates.py::render_document"
template_source_sha256 = "e8980f750caf167b930c91ab26b68058282fe65a90a308267d2aa789c92c7364"
template_variant = "compact-context-index"

[[answers]]
intent = "procedure"
question = "Where is the canonical provider-neutral AI review method?"
target = "s-overview"

[[answers]]
intent = "jev_howto"
question = "Where are the how to JEV rules and their change obligation checks?"
target = "s-overview"

[refs]
current_rules = "[ref:AGENTS.md#s-overview|id:KAIROS_FRAMEWORK_RULES|v:dynamic|rel:requires|tags:current,authority|src:framework]"
method = "[ref:workspace/docs/EVIDENCE_BASED_AI_REVIEW.md#s-change-obligations|id:WERKFADEN_EVIDENCE_BASED_AI_REVIEW|v:dynamic|rel:requires|tags:review,method|src:framework]"

[[search_contract]]
query = "Where is the canonical provider-neutral AI review method?"
expected = "KAIROS_REVIEW_METHOD_ENTRY#s-overview"
required_top_k = 5

[[search_contract]]
query = "Where are the how to JEV rules and their change obligation checks?"
expected = "KAIROS_REVIEW_METHOD_ENTRY#s-overview"
required_top_k = 5
+++
# Evidence-based AI review

## CONTEXT INDEX

- [Overview](#s-overview)

<a id="s-overview"></a>
## Overview

> Capsule: Routes the historical JEV name to the provider-neutral Evidence-Based AI Review method.

The canonical, provider-neutral review method is [Evidence-Based AI Review](../workspace/docs/EVIDENCE_BASED_AI_REVIEW.md), document `WERKFADEN_EVIDENCE_BASED_AI_REVIEW`.

It defines atomic propositions, separate support and evidence-sufficiency judgments, falsification, calibration, request boundaries and exact delivery binding. This entry point is a navigation alias, not a second rule source. JEV transport configuration remains separate from the method.

Use s-change-obligations, s-auditor-questions and s-question-adequacy in that canonical method; s-origin-coverage maps all 28 original rules. Keep this entry an alias. Do not create a competing method for each review attempt.
