# Vendored copy of pysal: the versioneer module, which looked the version up in git through a
# subprocess, is replaced by the value it returned here ("0+unknown", measured on 22.12.2026).


def get_versions():
    """Get version information (fixed value of the vendored copy)."""
    return {"version": "0+unknown", "full-revisionid": None, "dirty": None, "error": None, "date": None}
