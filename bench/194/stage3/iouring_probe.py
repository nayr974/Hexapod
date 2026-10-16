# 194 stage 3: the io_uring confinement probe. gx10-1, 2026-10-16.
#
# WHY THIS EXISTS: the derived spec selected VLLM_PLE_TABLE_MEMORY=disk (the
# build's io_uring path) because it is the ONLY PLE placement that clears the
# printed MemAvailable floor of 8.0 GiB. Whether io_uring is permitted inside a
# container under this box's confinement could not be settled by reading -- it
# needed a container start. It did NOT need an engine outage, which is the
# point: the outage's central question was answered for ~15 s and one
# throwaway container, with Tier A running and answering 200 throughout.
#
# HOST, unconfined, same syscall (425, io_uring_setup):
#   OK fd=3 features=0x3ffff
# /proc/sys/kernel/io_uring_disabled = 0  (0 = unrestricted)
# /proc/sys/kernel/io_uring_group    = -1 (unset; only consulted when disabled=2)
# /proc/sys/kernel/apparmor_restrict_unprivileged_io_uring: EXISTS, mode -rw-------
#   (root-only; its VALUE was never read. An earlier read of mine reported it
#    ABSENT, which was a PERMISSION failure printed as absence -- the probe
#    below is what settled the question, not that read.)
#
# CONTAINER, same confinement the stand-in would use:
#   --cap-add CAP_SYS_NICE --cap-add CAP_SYS_PTRACE --security-opt label=disable
#   image by digest sha256:03a956544e9f9b4b7ba91690469fbe7848bdbef29a7d2e0f5788368467bb3595
#   no GPU, no host network, no published port, nothing bound but the probe ro
#
# RESULT:
#   IOURING_INSIDE_CONTAINER: FAILED rc=-1 errno=1 (EPERM: Operation not permitted)
#     apparmor profile: docker-default (enforce)
#     CapEff: 00000000a88c25fb
#     Seccomp: 2
#   container exit code 1; AppArmorProfile=docker-default
#
# CONTROL, read before and after: live engine running since 2026-10-16T01:59:25Z,
# /v1/models http_200 both sides. The probe cannot have perturbed Tier A.
#
# CONSEQUENCE: the selected mode cannot run under this confinement, and every
# mode that can run breaches the floor (tmpfs by 1.83 GiB BEFORE any KV cache).
# The ways out are a host-wide sysctl needing sudo, or a capability/apparmor
# exception on a --network host box with 4 routable global IPv6 addresses.
# Neither is this session's to take. Stage 3 holds.
# Containers left behind (docker rm is refused here): iou-probe-194, t194-provenance.

import ctypes, ctypes.util, os, errno, sys
libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6", use_errno=True)
class P(ctypes.Structure):
    _fields_=[("sq_entries",ctypes.c_uint32),("cq_entries",ctypes.c_uint32),("flags",ctypes.c_uint32),
              ("sq_thread_cpu",ctypes.c_uint32),("sq_thread_idle",ctypes.c_uint32),("features",ctypes.c_uint32),
              ("wq_fd",ctypes.c_uint32),("resv",ctypes.c_uint32*3),
              ("sq_off",ctypes.c_uint64*8),("cq_off",ctypes.c_uint64*8)]
p=P(); ctypes.set_errno(0)
fd=libc.syscall(425, 8, ctypes.byref(p)); err=ctypes.get_errno()
if fd>=0:
    print(f"IOURING_INSIDE_CONTAINER: OK fd={fd} features=0x{p.features:x}"); os.close(fd); rc=0
else:
    print(f"IOURING_INSIDE_CONTAINER: FAILED rc={fd} errno={err} ({errno.errorcode.get(err,'?')}: {os.strerror(err)})"); rc=1
# also report the confinement this process is actually under
for f in ("/proc/self/attr/current","/proc/self/status"):
    try:
        t=open(f).read()
        if "attr" in f: print("  apparmor profile:", t.strip())
        else:
            for line in t.splitlines():
                if line.startswith(("Seccomp:","CapEff:")): print("  "+line)
    except Exception as e: print(f"  {f}: unreadable ({e})")
sys.exit(rc)
