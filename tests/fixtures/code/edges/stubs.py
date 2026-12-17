"""Typing stubs, protocols and callbacks: signatures something else fixes."""
import abc
import functools
from typing import AsyncIterator, Protocol, overload


@overload
def parse(value: str) -> int: ...
@overload
def parse(value: bytes) -> int: ...
def parse(value):
    return int(value)


class Reader(Protocol):
    def read(self, size: int) -> bytes: ...

    def close(self) -> None:
        """Release the handle."""


class Base(abc.ABC):
    @abc.abstractmethod
    def run(self, job, retries):
        """Run one job."""

    @property
    def name(self):
        return type(self).__name__


async def pages(client, size) -> AsyncIterator[list]:
    page = 0
    while True:
        yield await client.get(page, size)
        page += 1


def stub(path, mode):
    ...


def documented(path, mode):
    """Opens path; subclasses of the loader override it."""


@functools.lru_cache(maxsize=None)
def cached(key, default):
    return key


def outer(items, reverse):
    def by_name(item, index):
        return item.name

    key = lambda item, unused: item.size  # noqa: E731
    return sorted(items, key=by_name if reverse else key)


def calcola_età(età, unità):
    return età * 2
