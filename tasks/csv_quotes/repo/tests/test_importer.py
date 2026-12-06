from importer import parse_users

def test_simple():
    users = parse_users("id,name,email\n1,Ann,ann@example.com\n")
    assert users == [{"id": 1, "name": "Ann", "email": "ann@example.com"}]
