import os
from typing import List

def collect_source_files(root: str) -> List[str]:
    supported = (".py", ".js", ".ts")
    files = []

    for subdir, _, filenames in os.walk(root):
        for f in filenames:
            if f.endswith(supported):
                files.append(os.path.join(subdir, f))

    return files