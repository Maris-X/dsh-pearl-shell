# -*- coding: utf-8 -*-
"""验证「重启接管」的互斥量等待逻辑，不碰真实悬浮球。

做法：父进程先占一个**测试专用**互斥量模拟「旧进程还在跑」，
子进程调用 pet._acquire_single_instance(wait, name=测试名)：
  - wait=0 → 立刻放弃（返回 None）
  - wait=3 → 等到父进程释放后接管（返回非 None）

⚠️ 用独立互斥量名 `Global\\DSHWBTEST_RestartProbe`，
   绝不碰生产用的 `Global\\DSHWhaleBallSingleton`（真实球正占着它）。
"""
import ctypes
import ctypes.wintypes as wt
import subprocess
import sys
import time

PET_DIR = r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet"
PY = r"E:\University\Python\python3\python.exe"
MUTEX = "Global\\DSHWBTEST_RestartProbe"

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateMutexW.restype = wt.HANDLE
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
kernel32.ReleaseMutex.argtypes = [wt.HANDLE]
kernel32.CloseHandle.argtypes = [wt.HANDLE]

CHILD_SRC = r'''
import sys
sys.path.insert(0, r"{pet}")
import pet
holder = pet._acquire_single_instance(float(sys.argv[1]), sys.argv[2])
print("GOT" if holder is not None else "NONE")
'''


def run_child(wait_seconds: float) -> str:
    code = CHILD_SRC.format(pet=PET_DIR)
    out = subprocess.run(
        [PY, "-c", code, str(wait_seconds), MUTEX],
        capture_output=True, text=True, timeout=40,
        encoding="utf-8", errors="replace",
    )
    return (out.stdout or "").strip() or f"<stderr:{(out.stderr or '').strip()[:150]}>"


def main() -> int:
    passed = failed = 0

    def check(name, actual, expected):
        nonlocal passed, failed
        ok = actual == expected
        print(f"{'PASS' if ok else 'FAIL'} {name}  (got={actual} want={expected})")
        if ok:
            passed += 1
        else:
            failed += 1

    # ① 没人占：wait=0 也能拿到
    check("互斥量空闲时 wait=0 能拿到", run_child(0), "GOT")

    # ② 父进程占着：wait=0 应立刻放弃
    h = kernel32.CreateMutexW(None, False, MUTEX)
    if not h:
        print("创建测试互斥量失败")
        return 1

    check("被占用时 wait=0 放弃", run_child(0), "NONE")

    # ③ 父进程占着、子进程等 3 秒，1 秒后父进程释放 → 子进程应接管
    proc = subprocess.Popen(
        [PY, "-c", CHILD_SRC.format(pet=PET_DIR), "3", MUTEX],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace",
    )
    time.sleep(1.0)
    kernel32.ReleaseMutex(h)
    kernel32.CloseHandle(h)
    h = None
    try:
        out, err = proc.communicate(timeout=20)
        got = (out or "").strip() or f"<stderr:{(err or '').strip()[:150]}>"
    except subprocess.TimeoutExpired:
        proc.kill()
        got = "<timeout>"
    check("父进程 1 秒后释放，子进程等 3 秒能接管", got, "GOT")

    # ④ 等不到就放弃：父进程一直占着，子进程等 0.6 秒后应放弃
    h2 = kernel32.CreateMutexW(None, False, MUTEX)
    check("等不到时（0.6 秒）放弃", run_child(0.6), "NONE")
    if h2:
        kernel32.ReleaseMutex(h2)
        kernel32.CloseHandle(h2)

    print(f"\n结果：{passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
