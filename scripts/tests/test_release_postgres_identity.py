"""Retain historical receipts while requiring new database-bound release proofs."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import unittest
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('pg_storage', ROOT/'scripts/release_storage.py')
storage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(storage)


def receipt():
    return {'status':'PASS', 'image_id':'sha256:'+'a'*64,
            'initial_source_sha256':'b'*64, 'verification_sha256':'c'*64,
            'release':{'source_sha256':'b'*64},
            'checks':[{'name':name,'exit_code':0} for name in storage.REQUIRED_CHECKS]}


class PostgresReleaseIdentityTests(unittest.TestCase):
    def test_database_build_identity_is_stable_across_checkout_line_endings(self):
        spec = importlib.util.spec_from_file_location('pg_image',ROOT/'scripts/postgres_image.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'Dockerfile'
            with patch.object(module,'DOCKERFILE',path):
                path.write_bytes(b'FROM pinned\nRUN extension\n')
                original = module.image_tag()
                path.write_bytes(b'FROM pinned\r\nRUN extension\r\n')
                self.assertEqual(original,module.image_tag())

    def test_historical_receipt_is_not_reclassified_by_new_database_requirements(self):
        self.assertTrue(storage.complete_pass(receipt()))

    def test_new_database_release_requires_immutable_database_identity(self):
        original = receipt()
        original.update(database_release_required=True, database_image_id='sha256:'+'d'*64,
                        database_extensions={'vector':'0.8.7'})
        self.assertTrue(storage.complete_pass(original))
        for key, value in [('database_image_id','mutable:tag'), ('database_extensions',{}),
                           ('database_extensions',{'vector':'unknown'})]:
            with self.subTest(field=key, value=value):
                altered = deepcopy(original)
                altered[key] = value
                self.assertFalse(storage.complete_pass(altered))
