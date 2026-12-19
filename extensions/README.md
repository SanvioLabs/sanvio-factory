# Extensions

What a smaller factory, one that turns a capability on with
`scripts/extensions.py add <name>`, copies from this repo. Each folder here
holds one `extension.json`: the files that capability is made of, where each
goes, the rows it adds to that factory's tables, and the steps a person takes
after. Nothing in this factory reads these files; it already has everything
they name.

| Folder | Turns on |
|---|---|
| [`workflows/`](workflows/) | Running, building and checking workflows: the five workflow skills, their scripts, [`docs/building-workflows.md`](../docs/building-workflows.md), the two examples, and the examples again as a ready-made pack in that factory's workflows folder |

[`tests/test_extensions_manifest.py`](../tests/test_extensions_manifest.py)
checks each one against this repo: every file it names is here, every link
lands, and the tests it copies pass with only core and it present. Moving or
renaming a file it names fails that test until `extension.json` follows.
