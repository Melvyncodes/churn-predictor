"""Binding inputs to reviewed release records is not third-party certification."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

GRYZZLY_V2 = "https://doi.org/10.6084/m9.figshare.28114247.v2"
FILE_ROLES = {"archive", "subscriptions", "activity", "coverage"}

# Intentionally empty until the official package and reproducible normalization
# have been reviewed, including full first-month capture and outcome visibility.
# Never add a record based solely on an operator's supplied labels or checksums.
def load_reviewed_releases():
    return json.loads(Path(__file__).with_name("audited-releases.json").read_text(encoding="utf-8"))


def verify_release(audit_id, paths, reviewed):
    if audit_id not in reviewed:
        raise ValueError("No matching reviewed Gryzzly release. Obtain and audit the official source before fitting.")
    manifest = reviewed[audit_id]
    if (manifest["doi"] != GRYZZLY_V2 or manifest["release_version"] != 2
            or not isinstance(manifest["review_record"], str) or not manifest["review_record"].strip()
            or set(manifest["sha256"]) != FILE_ROLES or set(paths) != FILE_ROLES):
        raise ValueError("Invalid audited release record")
    try:
        through = datetime.fromisoformat(manifest["outcomes_observed_through_utc"].replace("Z", "+00:00"))
        if through.utcoffset() != timezone.utc.utcoffset(through):
            raise ValueError("Outcome cutoff must be UTC")
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError("Audit lacks a valid UTC outcome cutoff") from exc
    for role in sorted(FILE_ROLES):
        digest = manifest["sha256"][role]
        if not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError(f"Invalid reviewed SHA-256 for {role}")
        with paths[role].open("rb") as file:
            actual = hashlib.file_digest(file, "sha256").hexdigest()
        if actual != digest:
            raise ValueError(f"{role} does not match its reviewed SHA-256")
    return {"audit_id": audit_id, "doi": manifest["doi"],
            "release_version": manifest["release_version"], "review_record": manifest["review_record"],
            "sha256": dict(manifest["sha256"]), "outcomes_observed_through_utc": through.isoformat()}
