"""يبني CheckRepair.exe بـ PyInstaller.

الإصدار ثلاثة مقاطع فقط MAJOR.MINOR.PATCH في version.json، بلا حروف ولا بصمة ولا dirty.
أي تعديل يُحسب في المقطع الثالث: كل بناء يرفع PATCH بواحد، إلا إن طلبتَ غير ذلك:

    py -3 build.py                      # يرفع PATCH ويبني (1.0.0 ← 1.0.1)
    py -3 build.py --keep-version       # يبني بالرقم الحالي دون رفع
    py -3 build.py --bump minor|major   # يرفع مقطعًا أعلى ويصفّر ما بعده
    py -3 build.py --no-exe             # يرفع الرقم فقط
    py -3 build.py --no-user-settings   # لا يأخذ إعداداتي المحفوظة افتراضياتٍ للحزمة

الناتج: dist/CheckRepair-X.Y.Z.exe (وملف SHA-256 بجانبه) ونسخة dist/CheckRepair.exe.
الإعدادات: ما حفظه المستخدم يصير افتراضيَّ الحزمة (لا أسرار ولا ما يخصّ الجهاز في هذا المشروع)،
والملف المصدري defaults.json لا يُعدَّل.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION_JSON = ROOT / "version.json"
STAGING = ROOT / "build" / "staging"
NAME = "CheckRepair"


def read_version() -> dict[str, int]:
    """`{major, minor, patch}` من version.json."""
    return json.loads(VERSION_JSON.read_text(encoding="utf-8"))


def version_text() -> str:
    """الإصدار الحالي `X.Y.Z`."""
    v = read_version()
    return f"{v['major']}.{v['minor']}.{v['patch']}"


def bump(level: str) -> str:
    """يرفع مقطعًا ويصفّر ما بعده، ويكتب version.json. يعيد الإصدار الجديد."""
    data = read_version()
    if level == "major":
        data.update(major=data["major"] + 1, minor=0, patch=0)
    elif level == "minor":
        data.update(minor=data["minor"] + 1, patch=0)
    else:
        data["patch"] += 1
    VERSION_JSON.write_text(json.dumps(data) + "\n", encoding="utf-8")
    return version_text()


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


def write_version_resource(version: str) -> Path:
    """ملف موارد إصدار ويندوز (أربعة أجزاء داخليًّا فقط: X.Y.Z.0؛ المعروض X.Y.Z)."""
    parts = tuple(int(p) for p in version.split(".")) + (0,)
    tup = ", ".join(str(p) for p in parts)
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({tup}), prodvers=({tup}), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
      StringStruct('FileDescription', '{NAME}'), StringStruct('FileVersion', '{version}'),
      StringStruct('InternalName', '{NAME}'), StringStruct('OriginalFilename', '{NAME}.exe'),
      StringStruct('ProductName', '{NAME}'), StringStruct('ProductVersion', '{version}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
"""
    path = STAGING / "version_info.txt"
    path.write_text(text, encoding="utf-8")
    return path


def build_exe(version: str, use_user_settings: bool) -> list[Path]:
    """يبني الملف التنفيذي الواحد ويكتب بصمة SHA-256 للناتج المسمّى بالإصدار. يعيد المسارات."""
    defaults = stage_defaults(use_user_settings)
    version_file = write_version_resource(version)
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
    versioned = ROOT / "dist" / f"{NAME}-{version}.exe"
    shutil.copy2(built, versioned)
    digest = hashlib.sha256(versioned.read_bytes()).hexdigest()
    versioned.with_suffix(".exe.sha256").write_text(f"{digest}  {versioned.name}\n", encoding="utf-8")
    return [versioned, built]


def main() -> int:
    """نقطة الدخول."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bump", choices=["major", "minor", "patch"], default="patch")
    parser.add_argument("--keep-version", action="store_true")
    parser.add_argument("--no-exe", action="store_true")
    parser.add_argument("--no-user-settings", action="store_true")
    args = parser.parse_args()
    version = version_text() if args.keep_version else bump(args.bump)
    print(f"version {version}")
    if args.no_exe:
        return 0
    for out in build_exe(version, not args.no_user_settings):
        print("built", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
