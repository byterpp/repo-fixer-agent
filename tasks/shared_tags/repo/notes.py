class Note:
    def __init__(self, text, tags=[]):
        self.text = text
        self.tags = tags

    def add_tag(self, tag):
        if tag not in self.tags:
            self.tags.append(tag)
