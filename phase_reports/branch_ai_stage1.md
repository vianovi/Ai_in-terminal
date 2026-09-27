# Branch `ai` Stage 1: Structural Scan

## Directory Mapping

- __init__.py
- command.py
- ui.py
- subcommands/__init__.py
- subcommands/types.py
- subcommands/registry.py
- subcommands/run/__init__.py
- subcommands/run/command.py
- subcommands/run/storage.py
- subcommands/run/executor.py
- subcommands/run/session.py
- subcommands/run/safety.py
- subcommands/run/const.py
- subcommands/run/ui.py
- subcommands/help/__init__.py
- subcommands/help/command.py
- subcommands/help/ui.py
- subcommands/gitx/__init__.py
- subcommands/gitx/command.py
- subcommands/gitx/ui/__init__.py
- subcommands/gitx/ui/render.py
- subcommands/gitx/actions/__init__.py
- subcommands/gitx/actions/repo.py
- subcommands/gitx/actions/ai.py
- subcommands/gitx/core/__init__.py
- subcommands/gitx/core/git.py
- subcommands/mon/__init__.py
- subcommands/mon/command.py
- subcommands/mon/storage.py
- subcommands/mon/utils.py
- subcommands/mon/config.py
- subcommands/mon/sentinel.py
- subcommands/mon/const.py
- subcommands/mon/collectors/__init__.py
- subcommands/mon/collectors/system.py
- subcommands/mon/collectors/hardware.py
- subcommands/mon/collectors/process.py
- subcommands/mon/collectors/network.py
- subcommands/mon/ui/__init__.py
- subcommands/mon/ui/dashboard.py
- subcommands/mon/ui/reports.py
- subcommands/mon/ui/render.py
- subcommands/status/__init__.py
- subcommands/status/command.py
- subcommands/status/models.py
- subcommands/status/actions.py
- subcommands/status/deep_select.py
- subcommands/status/collectors.py
- subcommands/status/app.py
- subcommands/status/ui.py
- subcommands/status/keys.py

## Dependency Graph

### __init__.py

- imports: typing

### command.py

- imports: typing

- imports: system_logic.commands.ai

- imports: __future__

- imports: system_logic.commands.ai.subcommands

### ui.py

- imports: typing

- imports: system_logic.terminal.ansi

- imports: __future__

### subcommands/__init__.py

- imports: typing

### subcommands/types.py

- imports: typing

- imports: __future__

### subcommands/registry.py

- imports: typing

- imports: sys

- imports: importlib

- imports: __future__

### subcommands/run/__init__.py

- imports: typing

- imports: command

### subcommands/run/command.py

- imports: typing

- imports: system_logic.terminal

### subcommands/run/storage.py

- imports: typing

- imports: json

- imports: system_logic.terminal

- imports: const

- imports: sys

- imports: pathlib

- imports: datetime

- imports: json5

### subcommands/run/executor.py

- imports: typing

- imports: system_logic.terminal

- imports: system_logic.core

- imports: subprocess

- imports: system_logic.core.exec

- imports: time

### subcommands/run/session.py

- imports: typing

- imports: system_logic.terminal

- imports: subprocess

- imports: shutil

- imports: time

### subcommands/run/safety.py

- imports: typing

- imports: system_logic.terminal

- imports: const

- imports: socket

- imports: pathlib

- imports: shutil

- imports: shlex

### subcommands/run/const.py

- imports: typing

- imports: system_logic.core.paths

- imports: system_logic.core.safety

- imports: pathlib

- imports: re

### subcommands/run/ui.py

- imports: typing

- imports: const

- imports: system_logic.terminal

### subcommands/help/__init__.py

- imports: typing

### subcommands/help/command.py

- imports: typing

- imports: system_logic.terminal

- imports: __future__

- imports: system_logic.commands.ai.subcommands

### subcommands/help/ui.py

- imports: typing

- imports: __future__

### subcommands/gitx/__init__.py

- imports: typing

- imports: command

### subcommands/gitx/command.py

- imports: typing

- imports: ui.render

- imports: system_logic.terminal

- imports: __future__

- imports: actions.repo

- imports: core.git

- imports: actions.ai

- imports: pathlib

### subcommands/gitx/ui/__init__.py

- imports: typing

- imports: render

### subcommands/gitx/ui/render.py

- imports: typing

- imports: system_logic.core.utils

- imports: json

- imports: system_logic.terminal

- imports: __future__

- imports: core.git

- imports: system_logic.core.safety

- imports: pathlib

- imports: shlex

### subcommands/gitx/actions/__init__.py

- imports: typing

- imports: ai

- imports: repo

### subcommands/gitx/actions/repo.py

- imports: typing

- imports: ui.render

- imports: system_logic.terminal

- imports: __future__

- imports: core.git

- imports: pathlib

- imports: shutil

- imports: time

### subcommands/gitx/actions/ai.py

- imports: typing

- imports: json

- imports: system_logic.core.utils

- imports: ui.render

- imports: __future__

- imports: system_logic.terminal

- imports: system_logic.backends.api_gemini

- imports: core.git

- imports: pathlib

- imports: re

- imports: time

### subcommands/gitx/core/__init__.py

- imports: typing

- imports: git

### subcommands/gitx/core/git.py

- imports: typing

- imports: __future__

- imports: system_logic.terminal

- imports: subprocess

- imports: pathlib

- imports: re

- imports: shutil

- imports: system_logic.core.exec

### subcommands/mon/__init__.py

- imports: typing

- imports: command

### subcommands/mon/command.py

- imports: typing

- imports: ui

- imports: system_logic.terminal

- imports: psutil

### subcommands/mon/storage.py

- imports: typing

- imports: __future__

- imports: system_logic.terminal

- imports: sqlite3

- imports: system_logic.core.paths

- imports: datetime

- imports: system_logic.core.storage

### subcommands/mon/utils.py

- imports: typing

- imports: system_logic.terminal

- imports: subprocess

- imports: pathlib

- imports: re

- imports: datetime

- imports: shutil

- imports: shlex

### subcommands/mon/config.py

- imports: typing

- imports: system_logic.core.storage

- imports: system_logic.core.paths

- imports: __future__

### subcommands/mon/sentinel.py

- imports: os

- imports: typing

- imports: __future__

- imports: pathlib

- imports: threading

- imports: datetime

- imports: psutil

- imports: time

### subcommands/mon/const.py

- imports: typing

- imports: system_logic.core.paths

### subcommands/mon/collectors/__init__.py

- imports: typing

- imports: system

- imports: process

- imports: hardware

- imports: network

### subcommands/mon/collectors/system.py

- imports: typing

- imports: pathlib

- imports: time

- imports: psutil

### subcommands/mon/collectors/hardware.py

- imports: typing

- imports: __future__

- imports: pathlib

- imports: psutil

- imports: utils

### subcommands/mon/collectors/process.py

- imports: typing

- imports: psutil

### subcommands/mon/collectors/network.py

- imports: typing

- imports: __future__

- imports: utils

- imports: socket

- imports: threading

- imports: psutil

- imports: time

- imports: collections

### subcommands/mon/ui/__init__.py

- imports: typing

- imports: reports

- imports: dashboard

### subcommands/mon/ui/dashboard.py

- imports: os

- imports: collectors.process

- imports: config

- imports: socket

- imports: render

- imports: __future__

- imports: system_logic.terminal

- imports: sentinel

- imports: collectors.network

- imports: re

- imports: threading

- imports: psutil

- imports: utils

- imports: system_logic.core.storage

- imports: typing

- imports: pathlib

- imports: collectors.system

- imports: collections

- imports: textwrap

- imports: subprocess

- imports: system_logic.core.paths

- imports: sys

- imports: collectors.hardware

- imports: shutil

- imports: time

### subcommands/mon/ui/reports.py

- imports: os

- imports: typing

- imports: json

- imports: storage

- imports: __future__

- imports: system_logic.terminal

- imports: subprocess

- imports: system_logic.core.paths

- imports: sys

- imports: collectors.hardware

- imports: collectors.network

- imports: psutil

- imports: shutil

- imports: render

- imports: utils

- imports: time

### subcommands/mon/ui/render.py

- imports: typing

- imports: system_logic.terminal

- imports: __future__

- imports: re

- imports: collectors.network

- imports: time

### subcommands/status/__init__.py

- imports: typing

- imports: __future__

### subcommands/status/command.py

- imports: typing

- imports: __future__

- imports: collectors

- imports: app

- imports: sys

- imports: actions

- imports: deep_select

### subcommands/status/models.py

- imports: typing

- imports: dataclasses

- imports: __future__

### subcommands/status/actions.py

- imports: typing

- imports: json

- imports: __future__

- imports: models

- imports: system_logic.backends.api_gemini

- imports: system_logic.backends.local_ollama

- imports: time

- imports: urllib.request

- imports: urllib.error

### subcommands/status/deep_select.py

- imports: typing

- imports: keys

- imports: __future__

### subcommands/status/collectors.py

- imports: typing

- imports: json

- imports: urllib.error

- imports: __future__

- imports: models

- imports: system_logic.backends.api_gemini

- imports: system_logic.core.paths

- imports: system_logic.commands.ai.subcommands

- imports: pathlib

- imports: system_logic.core.routing

- imports: system_logic.backends.local_ollama

- imports: datetime

- imports: shutil

- imports: urllib.request

- imports: time

- imports: system_logic.core.last_error

### subcommands/status/app.py

- imports: typing

- imports: __future__

- imports: models

- imports: collectors

- imports: keys

- imports: actions

### subcommands/status/ui.py

- imports: typing

- imports: re

- imports: __future__

- imports: shutil

### subcommands/status/keys.py

- imports: typing

- imports: termios

- imports: __future__

- imports: sys

- imports: tty

- imports: dataclasses
