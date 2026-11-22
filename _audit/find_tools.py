# -*- coding: utf-8 -*-
import os
roots = [r"C:\Program Files", r"C:\Program Files (x86)", r"D:\\", r"C:\Users\nelom\AppData\Local", r"C:\Users\nelom\scoop"]
hits = []
for root in roots:
    if not os.path.isdir(root):
        continue
    for dirpath, dirnames, filenames in os.walk(root):
        depth = dirpath[len(root):].count(os.sep)
        if depth > 3:
            dirnames[:] = []
            continue
        for f in filenames:
            if f.lower() in ("git.exe", "python.exe", "node.exe"):
                hits.append(os.path.join(dirpath, f))
    if len(hits) > 40:
        break
print("\n".join(hits))
