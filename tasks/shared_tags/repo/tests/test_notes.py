from notes import Note

def test_add_tag():
    n = Note("hello")
    n.add_tag("x")
    assert n.tags == ["x"]
