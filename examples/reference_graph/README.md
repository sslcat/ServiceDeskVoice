# Synthetic reference catalog

This example maps alternate and preferred names for fictional equipment to stable identifiers in a small RDF/SKOS vocabulary. It includes version and license metadata using OWL and Dublin Core. Parameterized SPARQL resolves terms and walks the hierarchy. The fixtures contain no customer records, clinical data or biological material.

Run from this folder after installing RDFLib, using python -m unittest -v. The three tests cover canonical mapping, unmatched terms, transitive navigation and reuse metadata. This is a local reference-data exercise. It does not validate a production ontology, connect to an external data source or perform OWL reasoning.

In an interview, explain the difference between identifiers and labels, why an alternate label is safer than string substitution, and how versioned vocabulary and provenance can help other services reproduce results.