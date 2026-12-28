import re, pycaw, inspect
from pycaw.pycaw import AudioUtilities as A
import pycaw.utils as u, pycaw.constants as c
print([n for n in dir(A) if not n.startswith("__")])
for n in ("SetDefaultDevice","GetAllDevices","CreateDevice","GetDeviceEnumerator","GetMicrophone","GetSpeakers","GetEndpointDataFlow"):
    if hasattr(A, n): print(inspect.getsource(getattr(A, n)))
try:
    for d in A.GetAllDevices(): print(d.id, d.FriendlyName, d.state)
except Exception as e: print("ERR", repr(e))
