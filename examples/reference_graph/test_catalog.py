import unittest

from rdflib import Namespace
from rdflib.namespace import DCTERMS, OWL

from catalog import descendants, load_catalog, resolve


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.graph = load_catalog()
        self.catalog = Namespace("https://example.org/catalog/")

    def test_preferred_and_alternate_terms_resolve_to_same_id(self):
        record = [{"id": str(self.catalog.temperature_sensor), "label": "Temperature sensor"}]
        self.assertEqual(resolve(self.graph, "Temperature sensor"), record)
        self.assertEqual(resolve(self.graph, " thermometer "), record)
        self.assertEqual(resolve(self.graph, "unsupported"), [])

    def test_hierarchy_query_is_transitive(self):
        self.assertEqual(set(descendants(self.graph, self.catalog.equipment)), {
            str(self.catalog.sensor), str(self.catalog.temperature_sensor), str(self.catalog.pump)
        })

    def test_vocab_has_version_and_reuse_metadata(self):
        self.assertEqual(str(self.graph.value(self.catalog.vocabulary, OWL.versionInfo)), "1.0")
        self.assertIsNotNone(self.graph.value(self.catalog.vocabulary, DCTERMS.license))
