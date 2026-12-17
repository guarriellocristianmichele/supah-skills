def render(template, context, strict):
    return template.format(**context)


def area(width, height, unit="m"):
    return width * height


class Report:
    def title(self, name, locale):
        return name.title()

    @staticmethod
    def footer(page, total):
        return "page %d" % page
