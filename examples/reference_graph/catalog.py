"""Resolve catalog terms to stable IDs through a local RDF vocabulary."""
from pathlib import Path

from rdflib import Graph, Literal
from rdflib.plugins.sparql import prepareQuery


def load_catalog():
    return Graph().parse(Path(__file__).with_name("catalog.ttl"), format="turtle")


LOOKUP = prepareQuery("""
 PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
 SELECT DISTINCT ?concept ?label WHERE {
   ?concept a skos:Concept ; skos:prefLabel ?label ;
      (skos:prefLabel|skos:altLabel) ?alias .
   FILTER(LCASE(STR(?alias)) = LCASE(STR(?term)))
 } ORDER BY ?concept
""")


def resolve(graph, term):
    return [
        {"id": str(row.concept), "label": str(row.label)}
        for row in graph.query(LOOKUP, initBindings={"term": Literal(term.strip())})
    ]


def descendants(graph, ancestor):
    query = """
     PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
     SELECT DISTINCT ?concept WHERE {
        ?concept skos:broader+ ?ancestor .
     } ORDER BY ?concept
    """
    return [str(row.concept) for row in graph.query(query, initBindings={"ancestor": ancestor})]
