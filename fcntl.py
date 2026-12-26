LOCK_SH=1
LOCK_EX=2
LOCK_NB=4
LOCK_UN=8
F_DUPFD=0
def flock(f,op): return None
def lockf(f,op,l=0,s=0,w=0): return None
def ioctl(f,r,a=0): return 0
