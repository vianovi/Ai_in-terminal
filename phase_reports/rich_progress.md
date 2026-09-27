### Show progress while reading from a URL with wrap_file

Source: https://github.com/textualize/rich/blob/main/docs/source/progress.rst

Use rich.progress.wrap_file to wrap an existing file object and display a progress bar. You must set the expected number of bytes. Example reads a URL and prints its content line by line.

```python
from time import sleep
from urllib.request import urlopen

from rich.progress import wrap_file

response = urlopen("https://www.textualize.io")
size = int(response.headers["Content-Length"])

with wrap_file(response, size) as file:
    for line in file:
        print(line.decode("utf-8"), end="")
        sleep(0.1)
```

--------------------------------

### Progress class with context manager

Source: https://github.com/textualize/rich/blob/main/docs/source/progress.rst

Use Progress as a context manager to automatically start/stop the display. Add tasks with add_task() and update using advance. The loop continues until all tasks are finished.

```python
import time

from rich.progress import Progress

with Progress() as progress:

    task1 = progress.add_task("[red]Downloading...", total=1000)
    task2 = progress.add_task("[green]Processing...", total=1000)
    task3 = progress.add_task("[cyan]Cooking...", total=1000)

    while not progress.finished:
        progress.update(task1, advance=0.5)
        progress.update(task2, advance=0.3)
        progress.update(task3, advance=0.9)
        time.sleep(0.02)
```

--------------------------------

### DownloadColumn.render(task)

Source: https://github.com/textualize/rich/blob/main/docs/source/reference/progress.rst

Renders file size downloaded and total, e.g. '0.5/2.3 GB'. This method is part of the DownloadColumn class and returns a Text object.

```APIDOC
## DownloadColumn.render(task)

### Description
Renders file size downloaded and total, e.g. '0.5/2.3 GB'. This method calculates a common unit for completed and total.

### Method
render

### Parameters
- **task** (Task) - Required - The task for which to render the file size information.

### Return Type
Text

```

### Example

Source: https://github.com/textualize/rich/blob/main/docs/source/progress.rst

See [downloader.py](https://github.com/willmcgugan/rich/blob/master/examples/downloader.py) for a realistic application of a progress display. This script can download multiple concurrent files with a progress bar, transfer speed and file size.

--------------------------------

### Rich Library > Progress

Source: https://github.com/textualize/rich/blob/main/README.md

The columns may be configured to show any details you want. Built-in columns include percentage complete, file size, file speed, and time remaining. Here's another example showing a download in progress:

![progress](https://github.com/textualize/rich/raw/main/imgs/downloader.gif)

To try this out yourself, see [examples/downloader.py](https://github.com/textualize/rich/blob/main/examples/downloader.py) which can download multiple URLs simultaneously while displaying progress.
