"""The Netcasso engine: the renderers, the validator, icon lookup and the importer.

Moved unchanged from the skill's scripts (ADR 0002); only imports, data paths and the command
line were edited. Their `main()`s now live in `netcasso.cli`; `python -m netcasso.engine.<module>`
still runs the matching one. Call the engine through `netcasso.api`.
"""
