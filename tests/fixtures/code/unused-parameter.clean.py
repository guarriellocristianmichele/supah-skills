import abc


class Exporter(abc.ABC):
    @abc.abstractmethod
    def export(self, rows, path):
        """Write rows to path."""


class CsvExporter(Exporter):
    def export(self, rows, path):
        return "\n".join(",".join(r) for r in rows)


@app.route("/health")
def health(request):
    return "ok"


def total(items, _hook=None):
    return sum(items)


def log_all(message, *args, **kwargs):
    return message


def test_login(db, client):
    assert client.get("/").ok


def scale(factor):
    def apply(value):
        return value * factor
    return apply


def describe(name, age):
    return "{name} is {age}".format(**locals())


class Point:
    def __eq__(self, other):
        return True

    def plan(self):
        raise NotImplementedError


def on_change(old, new):
    return new
