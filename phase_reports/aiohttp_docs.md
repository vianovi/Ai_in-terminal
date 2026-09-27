### Stream response content to a file with iter_chunked()

Source: https://github.com/aio-libs/aiohttp/blob/master/docs/client_quickstart.rst

Use this snippet to save streaming response data to a file in chunks. This avoids loading the whole response into memory, which is essential for large files. The content attribute is an aiohttp.StreamReader instance.

```python3
with open(filename, 'wb') as fd:
    async for chunk in resp.content.iter_chunked(chunk_size):
        fd.write(chunk)
```

--------------------------------

### aiohttp.ClientSession()

Source: https://github.com/aio-libs/aiohttp/blob/master/docs/client_reference.rst

Constructor for the aiohttp client session. Configure default behavior for HTTP requests, including raising exceptions on error statuses, timeouts, SSL handling, proxy environment trust, redirect URL requoting, tracing, middlewares, buffer sizes, header limits, charset fallback, and SSL shutdown timeout.

```APIDOC
## aiohttp.ClientSession()

### Description
Creates a client session for making HTTP requests with configurable defaults for error handling, timeouts, SSL validation, proxy support, and other options. Parameters can often be overridden per-request.

### Constructor
`aiohttp.ClientSession(raise_for_status=False, timeout=ClientTimeout(total=300, sock_connect=30), auto_decompress=True, ssl=True, trust_env=False, requote_redirect_url=True, trace_configs=None, middlewares=(), read_bufsize=262144, max_line_size=None, max_field_size=None, max_headers=None, fallback_charset_resolver=None, ssl_shutdown_timeout=None)`

### Parameters
- **raise_for_status** (bool) – If True, raises `aiohttp.ClientResponseError` for responses with status >= 400. Can be overridden per-request. Default: False.
- **timeout** (aiohttp.ClientTimeout) – Settings structure. Default: total timeout 300 seconds, socket connect timeout 30 seconds. (Versionchanged in 3.10.9: sock_connect default changed to 30s.)
- **auto_decompress** (bool) – Automatically decompress response body. Default: True.
- **ssl** – SSL validation mode. True for default SSL check, False to skip validation, aiohttp.Fingerprint for fingerprint validation, or ssl.SSLContext for custom validation. Default: True. Can be overridden per-request.
- **trust_env** (bool) – Trust environment settings for proxy configuration. Default: False. When True, reads proxy credentials and HTTP Basic Auth from ~/.netrc (or NETRC env variable).
- **requote_redirect_url** (bool) – Apply URL requoting for redirect URLs if automatic redirection is enabled. Default: True.
- **trace_configs** (list of aiohttp.TraceConfig) – Used for client tracing. Default: None (tracing disabled).
- **middlewares** (sequence) – Middleware instances to apply to all session requests. Each middleware must match ClientMiddlewareType signature. Default: () (empty tuple). (Versionadded in 3.12.)
- **read_bufsize** (int) – Size of the read buffer. Default: 256 KiB (262144 bytes). Also bounds buffering on WebSocket connections.
- **max_line_size** (int) – Maximum allowed size of lines in responses.
- **max_field_size** (int) – Maximum allowed size of header name and value combined in responses.
- **max_headers** (int) – Maximum number of headers and trailers combined in responses.
- **fallback_charset_resolver** (callable) – Function receiving (ClientResponse, bytes) and returning a str encoding used for bytes.decode(). Called when charset is not known. Default: returns 'utf-8'.
- **ssl_shutdown_timeout** (float) – Timeout for SSL shutdown.

### Example
```python
import aiohttp

async def main():
    async with aiohttp.ClientSession(raise_for_status=True) as session:
        async with session.get('https://example.com') as resp:
            print(resp.status)
```

### Return Type
Returns an instance of aiohttp.ClientSession.

### Notes
- `raise_for_status` can be overridden per-request (e.g., `session.get(url, raise_for_status=False)`).
- `ssl` can be overridden per-request.
- The default `sock_connect` timeout changed to 30 seconds in version 3.10.9.
- Support for reading HTTP Basic Auth from ~/.netrc added in version 3.9.
- `middlewares` parameter added in version 3.12.
```

--------------------------------

### Catch aiohttp.ClientSSLError for both SSL errors

Source: https://github.com/aio-libs/aiohttp/blob/master/docs/client_advanced.rst

Catches aiohttp.ClientSSLError to handle both SSL verification failures (expired certificate) and certificate hostname mismatches. The exception type varies: ssl.SSLError for expired, ssl.CertificateError for wrong host.

```python3
try:
    await session.get('https://expired.badssl.com/')
except aiohttp.ClientSSLError as e:
    assert isinstance(e, ssl.SSLError)

try:
    await session.get('https://wrong.host.badssl.com/')
except aiohttp.ClientSSLError as e:
    assert isinstance(e, ssl.CertificateError)
```

### ## Streaming Response Content

Source: https://github.com/aio-libs/aiohttp/blob/master/docs/client_quickstart.rst

While methods [`read()`](client_reference.md#aiohttp.ClientResponse.read), [`json()`](client_reference.md#aiohttp.ClientResponse.json) and [`text()`](client_reference.md#aiohttp.ClientResponse.text) are very convenient you should use them carefully. All these methods load the whole response in memory.  For example if you want to download several gigabyte sized files, these methods will load all the data in memory. Instead you can use the [`content`](client_reference.md#aiohttp.ClientResponse.content) attribute. It is an instance of the [`aiohttp.StreamReader`](streams.md#aiohttp.StreamReader) class. The `gzip` and `deflate` transfer-encodings are automatically decoded for you:

```python3
async with session.get('https://api.github.com/events') as resp:
    await resp.content.read(10)
```

In general, however, you should use a pattern like this to save what is being streamed to a file:

```python3
with open(filename, 'wb') as fd:
    async for chunk in resp.content.iter_chunked(chunk_size):
        fd.write(chunk)
```

It is not possible to use [`read()`](client_reference.md#aiohttp.ClientResponse.read), [`json()`](client_reference.md#aiohttp.ClientResponse.json) and [`text()`](client_reference.md#aiohttp.ClientResponse.text) after explicit reading from [`content`](client_reference.md#aiohttp.ClientResponse.content).

--------------------------------

### Asynchronous Iteration Support > StreamReader.iter_chunked(n)

Source: https://github.com/aio-libs/aiohttp/blob/master/docs/streams.rst

#### *async* StreamReader.iter_chunked(n)

Iterates over data chunks with maximum size limit:

```python3
async for data in response.content.iter_chunked(1024):
    print(data)
```

To get chunks that are exactly *n* bytes, you could use the
[asyncstdlib.itertools](https://asyncstdlib.readthedocs.io/en/stable/source/api/itertools.html)
module:

```python3
chunks = batched(chain.from_iterable(response.content.iter_chunked(n)), n)
async for data in chunks:
    print(data)
```
