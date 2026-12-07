from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog_query_locations_v2 import source_map_row


class QueryLocationTests(unittest.TestCase):
    def test_visit_member_uses_target_query_location_not_statement_location(self):
        row = source_map_row(block_id="tree:1", member_id="visit:1",
            certificate_key="cert", ability="walk", source_file="/app/server.jac",
            source_sha256="a" * 64, node_kind="VisitStmt",
            statement_line=15, statement_column=9,
            query_line=15, query_column=15, rule_id="visit:1")
        self.assertEqual((row["line"], row["column"]), (15, 15))
        self.assertEqual((row["statement_line"], row["statement_column"]), (15, 9))
        self.assertEqual(row["location_kind"], "visit_target_loc")

    def test_ordinary_edge_location_remains_unchanged(self):
        row = source_map_row(block_id="tree:2", member_id="edge:1",
            certificate_key="cert", ability="walk", source_file="/app/server.jac",
            source_sha256="b" * 64, node_kind="EdgeRefTrailer",
            statement_line=20, statement_column=12,
            query_line=20, query_column=12, rule_id="edge:1")
        self.assertEqual((row["line"], row["column"]), (20, 12))
        self.assertEqual(row["location_kind"], "edge_ref_trailer_loc")

    def test_edge_location_cannot_shift(self):
        with self.assertRaisesRegex(ValueError, "must equal"):
            source_map_row(block_id="tree:2", member_id="edge:1",
                certificate_key="cert", ability="walk", source_file="/app/server.jac",
                source_sha256="b" * 64, node_kind="EdgeRefTrailer",
                statement_line=20, statement_column=12,
                query_line=20, query_column=13)


if __name__ == "__main__":
    unittest.main()
