"""يبني CheckRepair.exe بـ PyInstaller.

الإصدار ثلاثة مقاطع MAJOR.MINOR.PATCH في version.json، ولا يُرفع إلا بأمر صريح:

    py -3 build.py                      # بناء اختبار بالإصدار الحالي، اسمه يحمل بصمة الـ commit
    py -3 build.py --bump patch         # يرفع PATCH (أو minor أو major) ثم يبني
    py -3 build.py --release            # كالسابق + نسخة باسم الإصدار وحده (CheckRepair-1.0.0.exe)
    py -3 build.py --no-exe             # يختم البصمة فقط
    py -3 build.py --no-user-settings   # لا يأخذ إعداداتي المحفوظة افتراضياتٍ للحزمة

الإعدادات: ما حفظه المستخدم في إعداداته يصير افتراضيَّ الحزمة (لا أسرار ولا ما يخصّ الجهاز في هذا المشروع)،
والملف المصدري defaults.json لا يُعدَّل.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION_JSON = ROOT / "version.json"
VERSION_PY = ROOT / "checkrepair" / "_version.py"
STAGING = ROOT / "build" / "staging"
NAME = "CheckRepair"


def git_commit() -> str:
    """بصمة HEAD المختصرة، مع `+dirty` إن وُجدت تعديلات غير مودَعة."""
    try:
        head = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
        dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip()
        return head + ("+dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "nogit"


def read_version() -> dict[str, int]:
    """`{major, minor, patch}` من version.json."""
    return json.loads(VERSION_JSON.read_text(encoding="utf-8"))


def bump(level: str) -> None:
    """يرفع مقطعًا ويصفّر ما بعده (قاعدة الإصدار: عند الإصدار فقط)."""
    data = read_version()
    if level == "major":
        data.update(major=data["major"] + 1, minor=0, patch=0)
    elif level == "minor":
        data.update(minor=data["minor"] + 1, patch=0)
    else:
        data["patch"] += 1
    VERSION_JSON.write_text(json.dumps(data) + "\n", encoding="utf-8")


def stamp(commit: str) -> str:
    """يكتب `_version.py` ببصمة الـ commit وتاريخ البناء. يعيد نص الإصدار `X.Y.Z`."""
    v = read_version()
    version = f"{v['major']}.{v['minor']}.{v['patch']}"
    VERSION_PY.write_text(
        "# يولّده build.py — لا يُعدَّل يدويًّا.\n"
        f'__commit__ = "{commit}"\n__built__ = "{time.strftime("%Y-%m-%d %H:%M")}"\n', encoding="utf-8")
    return version


def stage_defaults(use_user_settings: bool) -> Path:
    """ينسخ defaults.json إلى مجلد مؤقت ويدمج فوقه إعدادات المستخدم المحفوظة إن طُلب."""
    sys.path.insert(0, str(ROOT))
    from checkrepair.core.settings import Settings, load_defaults
    STAGING.mkdir(parents=True, exist_ok=True)
    data = load_defaults()
    if use_user_settings:
        data = Settings().data  # الافتراضيات مدموجًا فوقها ما حفظه المستخدم
    target = STAGING / "defaults.json"
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def write_version_resource(version: str, commit: str) -> Path:
    """ملف موارد إصدار ويندوز (أربعة أجزاء داخليًّا فقط: X.Y.Z.0)."""
    parts = tuple(int(p) for p in version.split(".")) + (0,)
    tup = ", ".join(str(p) for p in parts)
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({tup}), prodvers=({tup}), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
      StringStruct('FileDescription', '{NAME}'), StringStruct('FileVersion', '{version}.0'),
      StringStruct('InternalName', '{NAME}'), StringStruct('OriginalFilename', '{NAME}.exe'),
      StringStruct('ProductName', '{NAME}'),
      StringStruct('ProductVersion', '{version} ({commit})')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
"""
    path = STAGING / "version_info.txt"
    path.write_text(text, encoding="utf-8")
    return path


def build_exe(version: str, commit: str, use_user_settings: bool, release: bool) -> list[Path]:
    """يبني الملف التنفيذي الواحد ويكتب بصمة SHA-256 لكل ناتج. يعيد مسارات النواتج."""
    defaults = stage_defaults(use_user_settings)
    version_file = write_version_resource(version, commit)
    sep = ";"
    subprocess.check_call([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", NAME, "--version-file", str(version_file),
        "--add-data", f"{ROOT / 'locales'}{sep}locales",
        "--add-data", f"{ROOT / 'icons'}{sep}icons",
        "--add-data", f"{VERSION_JSON}{sep}.",
        "--add-data", f"{defaults}{sep}.",
        "--hidden-import", "PySide6.QtSvg",
        str(ROOT / "run.pyw"),
    ], cwd=ROOT)
    built = ROOT / "dist" / f"{NAME}.exe"
    safe_commit = commit.replace("+", "-")
    outputs = [ROOT / "dist" / f"{NAME}-{version}-{safe_commit}.exe"]
    shutil.copy2(built, outputs[0])
    if release:
        outputs.append(ROOT / "dist" / f"{NAME}-{version}.exe")
        shutil.copy2(built, outputs[1])
    for out in outputs:
        digest = hashlib.sha256(out.read_bytes()).hexdigest()
        out.with_suffix(".exe.sha256").write_text(f"{digest}  {out.name}\n", encoding="utf-8")
    return outputs


def main() -> int:
    """نقطة الدخول."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bump", choices=["major", "minor", "patch"])
    parser.add_argument("--release", action="store_true")
    parser.add_argument("--no-exe", action="store_true")
    parser.add_argument("--no-user-settings", action="store_true")
    args = parser.parse_args()
    if args.bump:
        bump(args.bump)
    commit = git_commit()
    version = stamp(commit)
    print(f"version {version} · {commit}")
    if args.no_exe:
        return 0
    for out in build_exe(version, commit, not args.no_user_settings, args.release):
        print("built", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
