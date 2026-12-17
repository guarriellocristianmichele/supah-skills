import asyncio


async def fetch_all(urls, client):
    return await asyncio.gather(*(client.get(u) for u in urls))


async def lines(reader):
    for line in reader:
        yield line


async def copy(reader, writer):
    async for chunk in reader:
        writer.write(chunk)


async def first_rows(pool):
    async with pool.acquire() as conn:
        return conn.rows


class Handler:
    async def handle(self, request):
        raise NotImplementedError


class EchoHandler(Handler):
    async def handle(self, request):
        return request.body

    async def __aenter__(self):
        return self


@app.on_event("startup")
async def startup():
    app.state.ready = True
