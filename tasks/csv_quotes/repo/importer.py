def parse_users(text):
    """Parse CSV text with a header row `id,name,email` into a list of dicts."""
    lines = text.strip().splitlines()
    header = lines[0].split(",")
    users = []
    for line in lines[1:]:
        values = line.split(",")
        row = dict(zip(header, values))
        row["id"] = int(row["id"])
        users.append(row)
    return users
