# Licences

| What | Licence | Credit to give |
|---|---|---|
| `data/base/`, `data/photo/`, `data/sample_marienplatz.city.json`, `validation/`, the texts | [CC BY 4.0](LICENSES/CC-BY-4.0.txt) | "Datenquelle: Bayerische Vermessungsverwaltung – www.geodaten.bayern.de", and that windows, doors and wall colours were added |
| `data/osm/` | [ODbL 1.0](LICENSES/ODbL-1.0.txt) | "© OpenStreetMap contributors", with the link www.openstreetmap.org/copyright, and the credit above |
| `src/`, `tests/`, `pyproject.toml` | [MIT](LICENSES/MIT.txt), copyright 2026 Jingyao Zhou (Blockstaat) | the text of the licence with its copyright line |

The two data layers are kept apart so that whoever wants nothing from OpenStreetMap can take the base layer alone. No opening of the base layer
depends on OpenStreetMap. Joined with `overlay`, the result is a database under the ODbL that still owes the credit of CC BY 4.0.

None of the providers made, checked or endorsed this work. All of it comes without warranty: CC BY 4.0 section 5, ODbL sections 7 and 8, and the last paragraph of MIT.
