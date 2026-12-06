import csv
import io


def parse_users(text):
    """Parse CSV text with a header row `id,name,email` into a list of dicts."""
    users = []
    for row in csv.DictReader(io.StringIO(text.strip())):
        if not any((v or "").strip() for v in row.values()):
            continue
        row["id"] = int(row["id"])
        users.append(dict(row))
    return users
