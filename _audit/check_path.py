# -*- coding: utf-8 -*-
import winreg

for hive, sub in [(winreg.HKEY_LOCAL_MACHINE,
                   r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                  (winreg.HKEY_CURRENT_USER, r"Environment")]:
    try:
        with winreg.OpenKey(hive, sub) as k:
            v, t = winreg.QueryValueEx(k, "Path")
        print(sub, "=>", v)
    except OSError as e:
        print(sub, "ERR", e)
