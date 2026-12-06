from notes import Note

def test_independent_notes():
    a, b = Note("a"), Note("b")
    a.add_tag("work")
    assert b.tags == []

def test_passed_tags_kept_and_no_duplicates():
    n = Note("c", tags=["home"])
    n.add_tag("home")
    n.add_tag("todo")
    assert n.tags == ["home", "todo"]
