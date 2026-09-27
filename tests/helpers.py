import asyncio

class AsyncIter:
    def __init__(self, items):
        self.items = items
        self.idx = 0
    def __aiter__(self):
        return self
    async def __anext__(self):
        if self.idx < len(self.items):
            val = self.items[self.idx]
            self.idx += 1
            return val
        raise StopAsyncIteration

class MockResponse:
    def __init__(self, url, status, headers, content_chunks):
        self.url = url
        self.status = status
        self.headers = headers
        self.content_chunks = content_chunks
        self.content = self

    def raise_for_status(self):
        if self.status >= 400:
            raise Exception("HTTP Error")

    def iter_chunked(self, n):
        return AsyncIter(self.content_chunks)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

class MockRetryClient:
    def __init__(self, resp):
        self.resp = resp
    async def __aenter__(self):
        return self
    async def __aexit__(self, *args):
        pass
    def head(self, url, **kwargs):
        return self.resp
    def get(self, url, **kwargs):
        return self.resp
