from importer import parse_users

def test_quoted_comma():
    text = 'id,name,email\n2,"Kowalski, Jan",jan@example.com\n'
    assert parse_users(text) == [{"id": 2, "name": "Kowalski, Jan", "email": "jan@example.com"}]

def test_escaped_quote_and_blank_lines():
    text = 'id,name,email\n\n3,"Bob ""The Builder""",bob@example.com\n\n4,Eve,eve@example.com\n'
    users = parse_users(text)
    assert [u["name"] for u in users] == ['Bob "The Builder"', "Eve"]
    assert [u["id"] for u in users] == [3, 4]
