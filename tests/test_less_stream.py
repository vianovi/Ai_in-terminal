import subprocess
import time
from io import StringIO
from unittest.mock import patch

def test_pager():
    # Use less with options:
    # -R : allow ANSI colors
    # -F : quit if one screen
    # -X : do not clear screen on exit
    class Input(StringIO):
        def close(self):
            self.snapshot = self.getvalue()
            super().close()

    class Process:
        stdin = Input()
        waited = False

        def wait(self):
            self.waited = True

    process = Process()
    with patch("subprocess.Popen", return_value=process) as popen, patch("time.sleep") as sleep:
        p = subprocess.Popen(['less', '-R', '-F', '-X'], stdin=subprocess.PIPE, text=True)
        try:
            for i in range(50):
                p.stdin.write(f"Line {i} \033[36mCyan text\033[0m\n")
                p.stdin.flush()
                time.sleep(0.05)
            p.stdin.close()
            p.wait()
        except Exception as e:
            print(f"Error: {e}")

    popen.assert_called_once_with(['less', '-R', '-F', '-X'], stdin=subprocess.PIPE, text=True)
    assert process.waited and process.stdin.closed
    assert process.stdin.snapshot.count("\n") == 50
    assert "Line 49 \033[36mCyan text\033[0m\n" in process.stdin.snapshot
    assert sleep.call_count == 50
