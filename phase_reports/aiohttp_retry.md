### ExponentialRetry Strategy Configuration

Source: https://context7.com/inyutin/aiohttp_retry/llms.txt

Configure exponential backoff with custom timeouts, factors, and specific HTTP status codes for retries. Retries all server errors if enabled.

```python
import asyncio
from aiohttp_retry import RetryClient, ExponentialRetry

async def main():
    retry_options = ExponentialRetry(
        attempts=5,
        start_timeout=0.1,   # first wait: 0.1 * 2^1 = 0.2 s
        max_timeout=10.0,    # never wait more than 10 s
        factor=2.0,
        statuses={429, 503}, # also retry on rate-limit and service-unavailable
        retry_all_server_errors=True,
    )
    async with RetryClient(retry_options=retry_options) as client:
        async with client.get("https://httpbin.org/status/503") as response:
            print(f"Final status: {response.status}")

asyncio.run(main())
```

--------------------------------

### JitterRetry Strategy

Source: https://context7.com/inyutin/aiohttp_retry/llms.txt

Implements exponential backoff with random jitter. It adds a random interval to the base exponential wait time to further decorrelate retry storms across concurrent clients.

```python
import asyncio
from aiohttp_retry import RetryClient, JitterRetry

async def main():
    retry_options = JitterRetry(
        attempts=4,
        start_timeout=0.1,
        max_timeout=30.0,
        factor=2.0,
        random_interval_size=1.5,
    )
    async with RetryClient(retry_options=retry_options) as client:
        async with client.get("https://httpbin.org/status/503") as response:
            print(f"Final status: {response.status}")

asyncio.run(main())
```

--------------------------------

### Custom Retry Condition with evaluate_response_callback

Source: https://context7.com/inyutin/aiohttp_retry/llms.txt

Allows defining a custom asynchronous callback function to control retry logic at the response level. The callback should return `True` to skip retry or `False` to trigger a retry.

```python
import asyncio
from aiohttp import ClientResponse
from aiohttp_retry import RetryClient, ExponentialRetry

async def is_valid_json(response: ClientResponse) -> bool:
    """Retry if response body is not valid JSON."""
    try:
        await response.json()
        return True   # valid — do NOT retry
    except Exception:
        return False  # invalid — retry

async def main():
    retry_options = ExponentialRetry(
        attempts=5,
        evaluate_response_callback=is_valid_json,
    )
    async with RetryClient(retry_options=retry_options) as client:
        async with client.get("https://httpbin.org/json") as response:
            data = await response.json()
            print(data)

asyncio.run(main())
```

### ExponentialRetry — exponential backoff strategy

Source: https://context7.com/inyutin/aiohttp_retry/llms.txt

The ExponentialRetry strategy waits start_timeout * (factor ** attempt) seconds between retries, capped at max_timeout. This is the default strategy. It can be configured with parameters like attempts, start_timeout, max_timeout, factor, specific statuses to retry on, and whether to retry all server errors.

--------------------------------

### JitterRetry — exponential backoff with random jitter

Source: https://context7.com/inyutin/aiohttp_retry/llms.txt

JitterRetry extends ExponentialRetry by incorporating random jitter. It adds `random.uniform(0, random_interval_size) ** factor` to the base exponential wait time, which helps to decorrelate retry storms among concurrent clients.
