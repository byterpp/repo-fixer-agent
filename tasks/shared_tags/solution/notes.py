class Note:
    def __init__(self, text, tags=None):
        self.text = text
        self.tags = list(tags) if tags is not None else []

    def add_tag(self, tag):
        if tag not in self.tags:
            self.tags.append(tag)
