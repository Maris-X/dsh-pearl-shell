# -*- coding: utf-8 -*-
"""验证打包出来的 exe 里真的带了新代码。

做法：用 PyInstaller 自己的读取器打开 exe → 取出 PYZ → 取 pet 模块的 code object
→ 在常量表里找目标字符串。这样能证明「打包用的源码是最新的」，而不是靠时间戳猜。

用法: python verify_build.py <exe路径> <要查的字符串...>
"""
import sys
import types


def find_constant(code, needle, found=None):
    """递归扫 code object，找目标字符串。

    三种地方都要扫（只扫 co_consts 会漏方法名，2026-11-01 踩过）：
    - co_consts：字符串字面量（含注释字符串）
    - co_names / co_varnames：属性名、全局名（`self._watch_screens()` 的方法名在这）
    - co_name：函数 / 类自身的名字（`def _on_screens_changed` 的 code.co_name）
    """
    if found is None:
        found = []
    own = getattr(code, "co_name", "")
    if needle in own:
        found.append(own)
    for name in list(code.co_names) + list(code.co_varnames):
        if needle in name:
            found.append(name)
    for const in code.co_consts:
        if isinstance(const, types.CodeType):
            find_constant(const, needle, found)
        elif isinstance(const, str) and needle in const:
            found.append(const)
        elif isinstance(const, tuple):
            for item in const:
                if isinstance(item, str) and needle in item:
                    found.append(item)
    return found


def main() -> int:
    if len(sys.argv) < 3:
        print("用法: python verify_build.py <exe> <字符串...>")
        return 2
    exe, needles = sys.argv[1], sys.argv[2:]

    from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader

    archive = CArchiveReader(exe)
    names = list(archive.toc.keys())
    print(f"CArchive 顶层条目: {names[:12]}")

    # 主脚本（pet.py）作为一个条目直接放在 CArchive 顶层，不在 PYZ 里。
    pet_key = next((n for n in names if n.split("/")[-1].split(".")[0] == "pet"), None)
    if pet_key is not None:
        print(f"pet 主脚本 = {pet_key}（CArchive）")
        code = archive.extract(pet_key)
    else:
        pyz_name = next((n for n in names if n.endswith(".pyz")), None)
        if pyz_name is None:
            print(f"FAIL 既没有 pet 主脚本也没有 pyz（内容: {names}）")
            return 1
        print(f"pyz = {pyz_name}")
        tmp = "__wb_pyz_probe.pyz"
        with open(tmp, "wb") as fh:
            fh.write(archive.extract(pyz_name))
        pyz = ZlibArchiveReader(tmp)
        pet_key = next((k for k in pyz.toc if k.split(".")[-1] == "pet"), None)
        if pet_key is None:
            print(f"FAIL pyz 里也没有 pet（toc 前 20: {list(pyz.toc)[:20]}）")
            return 1
        print(f"pet 模块 = {pet_key}（PYZ）")
        code = pyz.extract(pet_key)
        import os

        os.remove(tmp)

    if isinstance(code, tuple):
        code = next((c for c in code if isinstance(c, types.CodeType)), None)
    if isinstance(code, (bytes, bytearray)):
        # CArchive 里存的是 marshal 后的 code object，要自己 load
        import marshal

        for skip in (16, 12, 8, 0):
            try:
                code = marshal.loads(bytes(code)[skip:])
                break
            except Exception:
                continue
    if not isinstance(code, types.CodeType):
        print(f"FAIL 取出来的不是 code object（{type(code)}）")
        return 1

    passed = failed = 0
    for needle in needles:
        hits = find_constant(code, needle)
        if hits:
            passed += 1
            print(f"PASS 找到 {needle!r}  (共 {len(hits)} 处，例: {hits[0]!r})")
        else:
            failed += 1
            print(f"FAIL 没找到 {needle!r}")

    import os

    if os.path.exists("__wb_pyz_probe.pyz"):
        os.remove("__wb_pyz_probe.pyz")
    print(f"\n结果：{passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
