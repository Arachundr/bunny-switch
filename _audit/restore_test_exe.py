# -*- coding: utf-8 -*-
"""Restore the phase-1 GUI exe into the test instance."""
import os
import shutil

KEEP = r"D:\Programs\BunnySwitch_test\BunnySwitch.exe.phase1"
DST = r"D:\Programs\BunnySwitch_test\BunnySwitch.exe"

shutil.copyfile(KEEP, DST)
print("test exe now", os.path.getsize(DST), "bytes")
