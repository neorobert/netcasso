# Icon licensing

## Shipped in every copy (public release included)
| set | terms (summary) | rule in Netcasso |
|---|---|---|
| Netcasso (`netcasso`, `netcasso-mono`, `netcasso-glass`, `netcasso-neon`, `generic/internet-www`, `generic/cloud-outline`) | original drawings, CC0 1.0: no conditions, no credit | free to alter and redistribute; diagrams carry no obligations |
| SVG Repo (current downloads) | CC0 (public domain) | alterable, no attribution needed; check each new download, SVG Repo hosts other licences too |
| IBM Carbon icons | Apache-2.0: free to use and modify; keep LICENSE + NOTICE with the files | credit "Icons: IBM Carbon (Apache-2.0)" in the legend |

`tools/build_release.py` reads each icon's `license` in the manifest and keeps only CC0-1.0 and
Apache-2.0 for the public release; anything else (unknown, TBD, vendor terms, GPL) stays in the
personal copy.

When a diagram uses icons that require attribution, the legend gets a one-line credit.
