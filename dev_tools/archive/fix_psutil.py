import sys, re

for f in sys.argv[1:]:
    with open(f, 'r') as fp:
        content = fp.read()
    content = re.sub(r'try:\s*\n\s*import psutil\s*\nexcept ImportError:\s*\n\s*pass\s*\n\s*psutil:\s*Any\s*=\s*None', 'import psutil', content)
    with open(f, 'w') as fp:
        fp.write(content)
