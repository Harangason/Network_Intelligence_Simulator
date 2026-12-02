"""Owned RequestUnit export and defensive public projection on isolated PG."""
from copy import deepcopy
from hashlib import sha256
from backend.nis.infrastructure.storage.saved_storage import ProjectArtifactStore
from backend.nis.engineering.projects.project_bundle import ProjectBundleService
from backend.tests.test_qwen_function_blocks_sql import (
    test_live_db_context_generated_proposal_review_apply_and_revision_file as existing_real_flow,
    test_failed_file_projection_rolls_back_db_mutation as existing_rollback_flow,
)


def test_fresh_request_export_matches_defensive_public_projection(monkeypatch, tmp_path):
    original_owned = ProjectArtifactStore._stage_owned_snapshot
    records = []
    exported = []
    original_export = ProjectBundleService.export
    def capture_export(self, *args, **kwargs):
        value = original_export(self, *args, **kwargs)
        exported.append(value)
        return value
    monkeypatch.setattr(ProjectBundleService, 'export', capture_export)
    def capture_owned(self, document):
        assert any(document is fresh for fresh in exported), (
            'RequestUnit must consume the actual fresh export, not another copy')

        # The public entry point projects exactly the same fresh export without
        # changing it. Stage to memory so no competing transaction is created.
        before = deepcopy(document)
        fake = object.__new__(ProjectArtifactStore)
        fake.project_id = self.project_id
        fake.folder = self.folder
        fake._stage_owned_snapshot = original_owned.__get__(fake)
        writes = []
        def stage(path, content, *, immutable=True):
            writes.append((path, content, immutable))
            return {'path': str(fake.path(path).relative_to(fake.folder)),
                    'sha256': sha256(content).hexdigest(), 'bytes': len(content)}
        fake.stage = stage
        expected = fake.stage_snapshot(document)
        assert document == before
        result = original_owned(self, document)
        assert result == expected
        records.append((result, writes))
        return result
    monkeypatch.setattr(ProjectArtifactStore, '_stage_owned_snapshot', capture_owned)
    # Existing real PG fixture performs actual RequestUnit export, commit,
    # FunctionBlock proposal/apply and persisted workflow-original checks.
    existing_real_flow(monkeypatch, tmp_path)
    assert records
    assert any(manifest['function_blocks'] for manifest, _ in records)
    for manifest, writes in records:
        for path, content, _ in writes:
            if path == 'manifest.json':
                continue  # Mutable pointer may refer to a later committed revision.
            actual = tmp_path / manifest['project_id'] / path
            assert actual.read_bytes() == content


def test_snapshot_write_failure_still_rolls_back_request(monkeypatch, tmp_path):
    existing_rollback_flow(monkeypatch, tmp_path)
