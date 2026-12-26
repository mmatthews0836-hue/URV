import unittest
from pathlib import Path

from ectd_index import Leaf, Section, Sequence
from ectd_statistics import calculate_sequence_statistics, compare_sequences


class SequenceStatisticsTests(unittest.TestCase):
    def sequence(self, number, nodes):
        return Sequence(number, Path(number), nodes)

    def test_counts_nested_sections_modules_and_extensions(self):
        sequence = self.sequence("0001", [
            Section("m1-admin", children=[
                Leaf("A", "regional/DOC.PDF", "new"),
                Section("details", children=[
                    Leaf("B", "m2/report.xml", "new"),
                    Leaf("C", "folder\\untyped", "new"),
                ]),
            ]),
            Leaf("D", None, "new"),
        ])
        result = calculate_sequence_statistics(sequence)
        self.assertEqual(result.sequence_number, "0001")
        self.assertEqual(result.document_count, 4)
        self.assertEqual(result.section_count, 2)
        self.assertEqual(result.documents_by_module, {"m1": 2, "m2": 1, "other": 1})
        self.assertEqual(result.documents_by_file_type, {"(no extension)": 2, ".pdf": 1, ".xml": 1})

    def test_empty_sequence(self):
        result = calculate_sequence_statistics(self.sequence("0000", []))
        self.assertEqual((result.document_count, result.section_count), (0, 0))
        self.assertEqual(result.documents_by_module, {})
        self.assertEqual(result.documents_by_file_type, {})

    def test_comparison_identity_duplicates_and_empty_sequences(self):
        shared = Leaf("Shared", "doc.pdf", "new")
        first_only = Leaf("First", "first.pdf", "new")
        repeated_first_only = Leaf("First", "first.pdf", "replace")
        different_title = Leaf("Other title", "doc.pdf", "new")
        first = self.sequence("0000", [Section("m1", children=[
            shared, first_only, repeated_first_only,
        ])])
        second = self.sequence("0001", [
            Leaf("Shared", "doc.pdf", "replace"), different_title,
        ])
        comparison = compare_sequences(first, second)
        self.assertEqual((comparison.first_sequence_number, comparison.second_sequence_number), ("0000", "0001"))
        self.assertEqual(comparison.unique_to_first, [first_only, repeated_first_only])
        self.assertEqual(comparison.unique_to_second, [different_title])
        empty = self.sequence("0002", [])
        self.assertEqual(compare_sequences(empty, empty).unique_to_first, [])
        self.assertEqual(compare_sequences(empty, first).unique_to_second,
                         [shared, first_only, repeated_first_only])


if __name__ == "__main__":
    unittest.main()
