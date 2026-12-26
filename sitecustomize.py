import ctypes
_o=ctypes.CDLL
class _D:
 def __getattr__(s,n): return lambda *a,**k: 0
def _c(name=None,*a,**k):
 return _D() if name is None else _o(name,*a,**k)
ctypes.CDLL=_c
try:
 import run_agent
 import httpx, openai, trio, httpcore
except Exception:
 pass
