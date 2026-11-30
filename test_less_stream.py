import subprocess
import time
import sys

def test_pager():
    # Use less with options:
    # -R : allow ANSI colors
    # -F : quit if one screen
    # -X : do not clear screen on exit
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

if __name__ == "__main__":
    test_pager()
