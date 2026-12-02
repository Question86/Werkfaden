"""Contracts for native task supersession and reopening."""

import json
import shutil
import tempfile
from pathlib import Path
import unittest
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from kairos import golden
from kairos.backup import create_backup, restore_drill
from kairos.constants import DYNAMIC_CANONICAL_FILES
from kairos.recovery import RecoveryError, _derived_paths, rebuild_derived_state
from kairos.search import search_database
from kairos.cli import build_parser, execute
from kairos.database import KnowledgeDatabase
from kairos.frontmatter import render_frontmatter
from kairos.governance import GovernanceError, authorized_task_transition
from kairos.goals import coverage_report
from kairos.heartbeat import run_heartbeat
from kairos.templates import pointer
from kairos.util import atomic_write_json, atomic_write_text
from kairos.workspace import database_path
from support import WorkspaceTestCase

from kairos.frontmatter import HeaderError, split_frontmatter
from kairos.templates import task_document


class TaskSupersessionHeaderTests(unittest.TestCase):
    def test_superseded_revision_preserves_criterion_reference_without_acceptance(self):
        criterion = {
            "id": "CRIT_HANDOFF",
            "description": "The original obligation stays visible.",
            "evidence_required": "A verified success report.",
        }
        text = task_document(
            task_id="TASK_PREDECESSOR",
            title="Handoff",
            objective="Preserve the original obligation.",
            workspace_id="TEST_HANDOFF",
            goal_id="GOAL_HANDOFF",
            milestone_id="MILESTONE_HANDOFF",
            criteria=[criterion],
            loop=1,
            revision=2,
            state="superseded",
        )
        parsed = split_frontmatter(text)

        self.assertEqual(parsed.metadata["state"], "superseded")
        self.assertEqual(parsed.metadata["revision"], 2)
        self.assertEqual(parsed.metadata["criteria"], ["CRIT_HANDOFF"])
        self.assertFalse(parsed.metadata.get("criterion_acceptance"))
        self.assertIn("- [ ] **CRIT_HANDOFF:", parsed.body)
        with self.assertRaisesRegex(HeaderError, "unsupported lifecycle state"):
            split_frontmatter(text.replace('state = "superseded"', 'state = "unknown"'))


class TaskSupersessionTests(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        self.db = KnowledgeDatabase(database_path(self.workspace))
        self.old = self.workspace / "tasks/task_TASK_0001.md"
        self.goal = self.workspace / "goals/GOAL_KAIROS_001.json"
        self.criteria = json.loads(self.goal.read_text(encoding="utf-8"))["milestones"][0]["criteria"]
        self.bug = next((self.workspace / "bugs").glob("*.md"))
        self.report = next((self.workspace / "reports").glob("*.md"))
        self.config = self.workspace / ".kairos/config.json"

    def required(self):
        config = json.loads(self.config.read_text(encoding="utf-8"))
        config["governance_enforcement"] = "required"
        atomic_write_json(self.config, config)

    def receiver(self, name="TASK_RECEIVER", criteria=None, relation="supersedes", track=True,
                 goal="GOAL_KAIROS_001", milestone="MILESTONE_KAIROS_01"):
        text = task_document(task_id=name, title=name, objective="Carry the outstanding work.",
                             workspace_id="KAIROS_TEST", goal_id=goal,
                             milestone_id=milestone, loop=1,
                             criteria=self.criteria if criteria is None else criteria)
        section = '\n<a id="s-handoff"></a>\n## Handoff\n\n> Capsule: Receive the pending work.\n\n'
        if relation:
            section += "Continue the original acceptance checks. " + pointer(
                "tasks/task_TASK_0001.md", section="s-objective", artifact_id="TASK_0001",
                version="dynamic", relation=relation) + "\n"
        if track:
            bug = split_frontmatter(self.bug.read_text(encoding="utf-8")).metadata
            section += "Retain the bug investigation. " + pointer(
                "bugs/" + self.bug.name, section=bug["answers"][0]["target"], artifact_id=bug["id"],
                version="dynamic", relation="tracks") + "\n"
        path = self.workspace / "tasks" / ("task_" + name + ".md")
        atomic_write_text(path, text + section)
        result = run_heartbeat(self.workspace, requested_mode="verify", changed_paths=["tasks/" + path.name])
        self.assertTrue(result["verified"], result["failures"])
        return path

    def cli(self, command, *args):
        return execute(build_parser().parse_args([command, "--workspace", str(self.workspace), *args]))

    def supersede(self, reason="Move outstanding work", **kw):
        criterion = kw.get("criterion", self.criteria[-1]["id"])
        return self.cli("supersede-task", "--id", "TASK_0001", "--successor", "TASK_RECEIVER",
                        "--active-criterion", criterion, "--reason", reason, *kw.get("extra", []))

    def reopen(self):
        return self.cli("reopen-task", "--id", "TASK_0001", "--reason", "Resume predecessor")

    def snapshot(self):
        with closing(self.db.connect(read_only=True)) as conn:
            return tuple(conn.execute(
                "SELECT revision,state,content_sha256 FROM artifacts WHERE artifact_id='TASK_0001'"
            ).fetchone())

    def coverage(self):
        return [(r["criterion_id"], r["requirements_met"]) for r in coverage_report(self.db)]

    def test_promoted_reversible_handoff_preserves_history_routing_and_coverage(self):
        self.receiver()
        self.required()
        original = self.old.read_text(encoding="utf-8")
        evidence = [p.read_bytes() for p in (self.goal, self.report, self.bug)]
        coverage = self.coverage()
        start = self.snapshot()
        result, rc = self.supersede()
        self.assertEqual(rc, 0, result)
        first = result["heartbeat"]["heartbeat_id"]
        self.assertEqual(self.snapshot()[:2], (start[0] + 1, "superseded"))
        doc = split_frontmatter(self.old.read_text(encoding="utf-8"))
        self.assertIn("id:TASK_RECEIVER", doc.metadata["refs"]["superseded_by"])
        self.assertIn(split_frontmatter(original).body.split('<a id="s-objective">', 1)[1], doc.body)
        self.assertEqual(self.coverage(), coverage)
        route = json.loads((self.workspace / "current.json").read_text(encoding="utf-8"))
        self.assertEqual((route["active_task"], route["active_criterion"]), ("TASK_RECEIVER", self.criteria[-1]["id"]))
        self.assertEqual(self.supersede()[0]["heartbeat"]["heartbeat_id"], first)
        reopened, rc = self.reopen()
        self.assertEqual(rc, 0, reopened)
        self.assertEqual(self.snapshot()[:2], (start[0] + 2, start[1]))
        self.assertNotIn("superseded_by", split_frontmatter(self.old.read_text(encoding="utf-8")).metadata["refs"])
        self.assertIn("Move outstanding work", self.old.read_text(encoding="utf-8"))
        self.assertEqual([p.read_bytes() for p in (self.goal, self.report, self.bug)], evidence)
        self.assertEqual(self.reopen()[0]["heartbeat"]["heartbeat_id"], reopened["heartbeat"]["heartbeat_id"])
        self.assertEqual(self.coverage(), coverage)

    def test_governance_refuses_an_ordinary_revision_in_both_directions(self):
        self.receiver()
        self.required()
        for direction in ("enter", "leave"):
            with self.subTest(direction=direction):
                self.cli("governance-status")
                saved = self.old.read_bytes()
                before = self.snapshot()
                doc = split_frontmatter(saved.decode("utf-8"))
                doc.metadata["revision"] += 1
                doc.metadata["state"] = "superseded" if direction == "enter" else "active"
                atomic_write_text(self.old, render_frontmatter(doc.metadata) + doc.body)
                with self.assertRaisesRegex(GovernanceError, "authorized"):
                    self.cli("promote", "tasks/task_TASK_0001.md")
                self.assertEqual(before, self.snapshot())
                self.old.write_bytes(saved)
            if direction == "enter":
                self.assertEqual(self.supersede()[1], 0)

    def test_no_open_criterion_owner_refuses_then_handoff_gives_no_credit(self):
        self.receiver(criteria=self.criteria[:-1])
        before = self.snapshot()
        missing = self.criteria[-1]["id"]
        self.assertFalse(dict(self.coverage())[missing])
        with self.assertRaisesRegex(ValueError, missing):
            self.supersede()
        self.assertEqual(before, self.snapshot())
        self.receiver(name="TASK_CRITERION_OWNER", criteria=self.criteria[-1:], relation=None, track=False)
        self.assertEqual(self.supersede(criterion=self.criteria[0]["id"])[1], 0)
        self.assertFalse(dict(self.coverage())[missing])
        result, rc = self.cli("finalize")
        self.assertNotEqual(rc, 0, result)
        blockers = [b for b in result["blockers"] if b["type"] == "goal_coverage"]
        self.assertTrue(any(row["criterion_id"] == missing for b in blockers for row in b["criteria"]))

    def test_external_edit_permit_cannot_authorize_transition_in_heartbeat(self):
        self.receiver()
        self.required()
        for direction in ("enter", "leave"):
            saved = self.old.read_bytes()
            before = self.snapshot()
            self.cli("action-permit", "--path", "tasks/task_TASK_0001.md", "--reason", "Ordinary task edit")
            doc = split_frontmatter(saved.decode("utf-8"))
            doc.metadata["revision"] += 1
            doc.metadata["state"] = "superseded" if direction == "enter" else "active"
            atomic_write_text(self.old, render_frontmatter(doc.metadata) + doc.body)
            result, rc = self.cli("heartbeat", "--mode", "verify", "--changed", "tasks/task_TASK_0001.md")
            self.assertNotEqual(rc, 0)
            self.assertIn("requires its authorized", str(result["failures"]))
            self.assertEqual(self.snapshot(), before)
            self.old.write_bytes(saved)
            self.cli("heartbeat", "--mode", "verify", "--changed", "tasks/task_TASK_0001.md")
            if direction == "enter":
                self.assertEqual(self.supersede()[1], 0)

    def test_missing_bug_receiver_then_separate_owner(self):
        self.receiver(track=False)
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "bug receiver"):
            self.supersede()
        self.assertEqual(self.snapshot(), before)
        self.receiver(name="TASK_BUG_OWNER", relation=None)
        self.assertEqual(self.supersede()[1], 0)
        self.assertIn("TASK_BUG_OWNER", self.old.read_text(encoding="utf-8"))

    def test_refusal_precedes_writes_and_retry_is_revision_bound(self):
        self.receiver()
        self.required()
        before = self.snapshot()
        for kwargs, error in [({"reason": "  "}, "reason"), ({"criterion": "CRIT_MISSING"}, "active-criterion")]:
            with self.assertRaisesRegex(ValueError, error):
                self.supersede(**kwargs)
            self.assertEqual(self.snapshot(), before)
        with self.assertRaisesRegex(ValueError, "distinct"):
            self.cli("supersede-task", "--id", "TASK_0001", "--successor", "TASK_0001", "--reason", "Self")
        self.supersede()
        with self.assertRaisesRegex(ValueError, "open predecessor"):
            self.supersede(reason="Conflicting revision")
        self.reopen()
        with self.assertRaisesRegex(ValueError, "stale"):
            self.supersede(extra=["--expected-revision", str(before[0])])
        self.assertEqual(self.cli("supersede-task", "--id", "TASK_0001", "--successor", "TASK_RECEIVER",
                                  "--reason", "Repeat handoff", "--expected-revision", str(before[0] + 2))[1], 0)

    def test_interrupted_candidate_resumes_exact_bytes_and_single_handoff(self):
        self.receiver()
        self.required()
        with patch("kairos.cli.run_heartbeat", side_effect=RuntimeError("simulated interruption")):
            with self.assertRaisesRegex(RuntimeError, "simulated interruption"):
                self.supersede()
        staged = self.old.read_bytes()
        self.assertEqual(self.snapshot()[1], "active")
        first, rc = self.supersede()
        self.assertEqual(rc, 0, first)
        self.assertEqual(staged, self.old.read_bytes())
        self.assertEqual(self.old.read_text(encoding="utf-8").count('<a id="s-task-transition-r'), 1)
        self.assertEqual(first["heartbeat"]["heartbeat_id"], self.supersede()[0]["heartbeat"]["heartbeat_id"])

    def test_wrong_edge_refuses_without_revision(self):
        self.receiver(relation="references")
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "supersedes pointer"):
            self.supersede()
        self.assertEqual(self.snapshot(), before)


    def test_cross_goal_handoff_keeps_criterion_owners_in_original_goal(self):
        second = json.loads(self.goal.read_text(encoding="utf-8").replace("GOAL_KAIROS_001", "GOAL_OTHER")
                            .replace("MILESTONE_KAIROS_01", "MILESTONE_OTHER").replace("CRIT_KAIROS_", "CRIT_OTHER_"))
        atomic_write_json(self.goal.parent / "GOAL_OTHER.json", second)
        self.receiver("TASK_ORIGINAL_OWNER", relation=None, track=False)
        different = second["milestones"][0]["criteria"]
        self.receiver(criteria=different, goal="GOAL_OTHER", milestone="MILESTONE_OTHER")
        self.required()
        result, rc = self.supersede(criterion=different[-1]["id"])
        self.assertEqual(rc, 0, result)
        route = json.loads((self.workspace / "current.json").read_bytes())
        self.assertEqual([route[k] for k in ("active_goal", "active_milestone", "active_task", "active_criterion")],
                         ["GOAL_OTHER", "MILESTONE_OTHER", "TASK_RECEIVER", different[-1]["id"]])
        self.assertIn("TASK_ORIGINAL_OWNER", self.old.read_text(encoding="utf-8"))

    def test_closed_successor_and_conflicting_effective_link_refuse(self):
        receiver = self.receiver()
        for state, link, diagnostic in (("completed", None, "open task"), ("active", True, "cycle")):
            doc = split_frontmatter(receiver.read_text(encoding="utf-8"))
            doc.metadata.update(state=state, revision=doc.metadata["revision"] + 1)
            if link:
                doc.metadata.setdefault("refs", {})["superseded_by"] = pointer(
                    "tasks/task_TASK_0001.md", section="s-objective", artifact_id="TASK_0001", relation="next")
            atomic_write_text(receiver, render_frontmatter(doc.metadata) + doc.body)
            self.assertTrue(run_heartbeat(self.workspace, requested_mode="verify")["verified"])
            before = self.snapshot()
            with self.assertRaisesRegex(ValueError, diagnostic):
                self.supersede()
            self.assertEqual(self.snapshot(), before)

    def test_reopen_restores_blocked_and_refuses_a_closed_scope(self):
        doc = split_frontmatter(self.old.read_text(encoding="utf-8"))
        doc.metadata.update(state="blocked", revision=doc.metadata["revision"] + 1)
        atomic_write_text(self.old, render_frontmatter(doc.metadata) + doc.body)
        self.receiver()
        self.assertEqual(self.supersede()[1], 0)
        self.assertEqual(self.reopen()[1], 0)
        self.assertEqual(self.snapshot()[1], "blocked")
        self.cli("supersede-task", "--id", "TASK_0001", "--successor", "TASK_RECEIVER",
                 "--reason", "Hand off again", "--expected-revision", str(self.snapshot()[0]))
        goal = json.loads(self.goal.read_bytes())
        goal["state"] = "superseded"
        goal["milestones"][0]["state"] = "superseded"
        atomic_write_json(self.goal, goal)
        self.assertTrue(run_heartbeat(self.workspace, requested_mode="verify")["verified"])
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "closed scope"):
            self.reopen()
        self.assertEqual(self.snapshot(), before)

    def test_search_frontier_close_protection_and_restore(self):
        self.receiver()
        self.required()
        def open_count():
            with closing(self.db.connect(read_only=True)) as conn:
                return conn.execute("SELECT COUNT(*) FROM artifacts WHERE document_type='task' AND state IN ('active','blocked')").fetchone()[0]
        before = open_count()
        self.assertEqual(self.supersede()[1], 0)
        self.assertEqual(open_count(), before - 1)
        hits = search_database(self.db, "TASK_0001", limit=20)["results"]
        self.assertTrue(any(hit["artifact_id"] == "TASK_0001" and hit["state"] == "superseded" for hit in hits))
        hits = search_database(self.db, "Move outstanding work", limit=20)["results"]
        self.assertTrue(any(hit["artifact_id"] == "TASK_0001" for hit in hits))
        frontier = (self.workspace / "ACTIVE.md").read_text(encoding="utf-8")
        self.assertIn("TASK_RECEIVER", frontier)
        goal_bytes = self.goal.read_bytes()
        with self.assertRaisesRegex(ValueError, "superseded"):
            self.cli("close-task", "--id", "TASK_0001")
        self.assertEqual(goal_bytes, self.goal.read_bytes())
        saved = self.snapshot()
        b = create_backup(self.workspace)
        self.assertTrue(b["verification"]["verified"])
        self.assertTrue(restore_drill(self.workspace, b["backup_id"])["verified"])
        # Exercise the native source-only rebuild with retained promotion and heartbeat receipts.
        for path in _derived_paths(self.workspace):
            if path.is_file():
                path.unlink()
        self.assertTrue(rebuild_derived_state(self.workspace)["verified"])
        self.assertEqual(self.snapshot(), saved)
        route = json.loads((self.workspace / "current.json").read_bytes())
        self.assertEqual((route["active_task"], route["active_criterion"]), ("TASK_RECEIVER", self.criteria[-1]["id"]))
        self.assertEqual(self.reopen()[1], 0)
        self.assertEqual(open_count(), before)
        self.assertTrue(any(row["artifact_id"] == "TASK_0001" and row["state"] == "active"
                            for row in search_database(self.db, "TASK_0001", limit=20)["results"]))

    def test_projection_interruption_after_promotion_resumes_once(self):
        self.receiver()
        self.required()
        before = self.snapshot()
        with patch("kairos.heartbeat.refresh_dynamic_canonicals", side_effect=RuntimeError("projection interruption")):
            result, rc = self.supersede()
        self.assertNotEqual(rc, 0, result)
        self.assertEqual(self.snapshot()[:2], (before[0] + 1, "superseded"))
        saved = self.old.read_bytes()
        result, rc = self.supersede()
        self.assertEqual(rc, 0, result)
        self.assertEqual(self.old.read_bytes(), saved)
        self.assertEqual(result["heartbeat"]["heartbeat_id"], self.supersede()[0]["heartbeat"]["heartbeat_id"])

    def test_state_preserving_revision_after_handoff_preserves_history(self):
        self.receiver()
        self.required()
        self.supersede()
        doc = split_frontmatter(self.old.read_text(encoding="utf-8"))
        doc.metadata["revision"] += 1
        self.cli("action-permit", "--path", "tasks/task_TASK_0001.md", "--reason", "Clarify the historical note")
        atomic_write_text(self.old, render_frontmatter(doc.metadata) + doc.body + "\nHistorical note retained.\n")
        result, rc = self.cli("heartbeat", "--mode", "verify", "--changed", "tasks/task_TASK_0001.md")
        self.assertEqual(rc, 0, result)
        self.assertEqual(self.snapshot()[:2], (doc.metadata["revision"], "superseded"))
        self.assertEqual(self.reopen()[1], 0)


    def test_competing_retries_share_receipt_and_competing_reasons_refuse(self):
        self.receiver()
        self.required()
        before = self.snapshot()
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(self.supersede) for _ in range(2)]
            results = [job.result(timeout=30) for job in jobs]
        self.assertTrue(all(rc == 0 for _, rc in results), results)
        self.assertEqual(len({result["heartbeat"]["heartbeat_id"] for result, _ in results}), 1)
        self.assertEqual(self.snapshot()[:2], (before[0]+1, "superseded"))
        with self.assertRaisesRegex(ValueError, "open predecessor"):
            self.supersede(reason="Conflicting second invocation")
        self.assertEqual(self.snapshot()[:2], (before[0]+1, "superseded"))

    def test_mismatched_command_task_or_source_revision_cannot_admit_candidate(self):
        self.receiver()
        self.required()
        saved = self.old.read_bytes()
        before = self.snapshot()
        route = json.loads((self.workspace / "current.json").read_bytes())
        for field, value in (("command", "heartbeat"), ("task", "TASK_RECEIVER"), ("revision", 999)):
            with self.subTest(field=field):
                def altered(db, action_id, binding):
                    return authorized_task_transition(db, action_id, {**binding, field: value})
                with patch("kairos.cli.authorized_task_transition", side_effect=altered):
                    with self.assertRaisesRegex(GovernanceError, "governed command|current task revision"):
                        self.supersede()
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(self.old.read_bytes(), saved)
                selection = json.loads((self.workspace / "current.json").read_bytes())
                self.assertEqual((route["active_task"], route["active_criterion"]),
                                 (selection["active_task"], selection["active_criterion"]))


    def test_external_rebuild_proof_requires_an_exact_revision(self):
        self.receiver()
        before_backup = create_backup(self.workspace)["backup_id"]
        self.required()
        result, rc = self.supersede()
        self.assertEqual(rc, 0, result)
        expected = self.snapshot()
        after_backup = create_backup(self.workspace)["backup_id"]
        config = json.loads(self.config.read_bytes())

        def clean_workspace(root):
            clean = root / "workspace"
            (clean / ".kairos").mkdir(parents=True)
            shutil.copyfile(self.config, clean / ".kairos/config.json")
            for directory in set(config["document_roots"]) | {"goals"}:
                source = self.workspace / directory
                if source.is_dir():
                    shutil.copytree(source, clean / directory, dirs_exist_ok=True)
            for rel in set(config["canonical_files"]) - set(DYNAMIC_CANONICAL_FILES):
                if (self.workspace / rel).is_file() and not (clean / rel).exists():
                    (clean / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(self.workspace / rel, clean / rel)
            return clean

        for mode in ("no-proof", "older-backup", "corrupt-backup", "different-source", "verified-backup"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as name:
                clean = clean_workspace(Path(name))
                if mode != "no-proof":
                    backup = before_backup if mode == "older-backup" else after_backup
                    package = clean / "backups" / backup
                    shutil.copytree(self.workspace / "backups" / backup, package)
                    if mode == "corrupt-backup":
                        with (package / "sources.zip").open("ab") as stream:
                            stream.write(b"changed")
                    if mode == "different-source":
                        with (clean / "tasks" / self.old.name).open("a", encoding="utf-8") as stream:
                            stream.write("\nUnauthenticated change.\n")
                if mode != "verified-backup":
                    with self.assertRaisesRegex(RecoveryError, "requires a matching native promotion receipt"):
                        rebuild_derived_state(clean)
                    self.assertFalse(database_path(clean).exists())
                    continue
                restored = rebuild_derived_state(clean)
                self.assertTrue(restored["verified"], restored)
                with closing(KnowledgeDatabase(database_path(clean)).connect(read_only=True)) as conn:
                    row = conn.execute("SELECT revision,state,content_sha256 FROM artifacts WHERE artifact_id='TASK_0001'").fetchone()
                    self.assertEqual(tuple(row), expected)
                selected = json.loads((clean / "current.json").read_bytes())
                self.assertEqual((selected["active_task"], selected["active_criterion"]),
                                 ("TASK_RECEIVER", self.criteria[-1]["id"]))



class SealedSnapshotHandoffTests(unittest.TestCase):
    def test_evidenced_successor_closure_and_sealed_snapshot_rebuild(self):
        framework = Path(__file__).resolve().parents[3]
        bootstrap_check = golden._verify_golden_bootstrap

        def add_handoff_before_bootstrap_check(workspace, *args, **kwargs):
            def command(name, *options):
                parsed = build_parser().parse_args([name, "--workspace", str(workspace), *options])
                payload, rc = execute(parsed)
                self.assertEqual(rc, 0, payload)
                return payload

            previous = "TASK_EARLIER"
            relative = "tasks/task_TASK_EARLIER.md"
            command("action-permit", "--path", relative, "--path", "tasks/task_TASK_0001.md",
                    "--reason", "Prepare the two contracts for the handoff fixture.")
            goal = json.loads((workspace / "goals/GOAL_KAIROS_001.json").read_bytes())
            milestone = goal["milestones"][0]
            atomic_write_text(workspace / relative, task_document(
                task_id=previous, title="Earlier task", objective="Transfer the outstanding checks.",
                workspace_id="KAIROS_GOLDEN_STARTER", goal_id=goal["id"], milestone_id=milestone["id"],
                loop=1, criteria=milestone["criteria"],
            ))
            target = workspace / "tasks/task_TASK_0001.md"
            successor = split_frontmatter(target.read_text(encoding="utf-8"))
            successor.metadata["revision"] += 1
            inherited = pointer(relative, section="s-objective", artifact_id=previous,
                                version="dynamic", relation="supersedes")
            handoff = ('\n<a id="s-handoff"></a>\n## Handoff\n\n> Capsule: Receive the earlier checks.\n\n'
                       + "Complete the outstanding checks. " + inherited + "\n")
            atomic_write_text(target, render_frontmatter(successor.metadata) + successor.body + handoff)
            promotion = run_heartbeat(workspace, requested_mode="verify")
            self.assertTrue(promotion["verified"], promotion["failures"])
            command("supersede-task", "--id", previous, "--successor", "TASK_0001",
                    "--reason", "Complete the checks in the active bootstrap task.")
            command("search", "Which KAIROS task is active next?")
            return bootstrap_check(workspace, *args, **kwargs)

        with tempfile.TemporaryDirectory() as name:
            target = Path(name) / "starter"
            with patch.object(golden, "_verify_golden_bootstrap", side_effect=add_handoff_before_bootstrap_check):
                golden.build_golden_template(source_root=framework / "kairos", target_root=target,
                                             source_commit="7" * 40, framework_root=framework)
            workspace = target / "kairos_workspace"
            self.assertTrue(golden.verify_golden_template(workspace)["verified"])
            self.assertFalse((workspace / ".kairos/receipts").exists())
            self.assertFalse((workspace / "backups").exists())
            successor = split_frontmatter((workspace / "tasks/task_TASK_0001.md").read_text(encoding="utf-8"))
            self.assertEqual(successor.metadata["state"], "completed")
            self.assertIn('<a id="s-handoff"></a>', successor.body)
            self.assertTrue(rebuild_derived_state(workspace)["verified"])
            with closing(KnowledgeDatabase(database_path(workspace)).connect(read_only=True)) as conn:
                row = conn.execute("SELECT state,revision FROM artifacts WHERE artifact_id='TASK_EARLIER'").fetchone()
                self.assertEqual(tuple(row), ("superseded", 2))


if __name__ == "__main__":
    unittest.main()
