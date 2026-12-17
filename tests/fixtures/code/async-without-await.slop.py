import json


async def load_settings(path):
    with open(path) as f:
        return json.load(f)


class Cache:
    def __init__(self):
        self.data = {}

    async def get(self, key):
        return self.data.get(key)


async def outer(items):
    async def inner(item):
        return await item.read()
    return [inner(i) for i in items]
