"""Build in a staging folder, leaving an existing singer untouched."""

import argparse, shutil, sys, tempfile
from pathlib import Path
from audio import HERE
import catalog, verify
from recipe import Recipe

ROOT = HERE.parent


def ask(label):
    return (
        Path(input(label + " > ").strip().strip('"').strip("'")).expanduser().resolve()
    )


def install_settings(singer, platform):
    name = {"win32": "KiritanSettings.exe", "darwin": "KiritanSettings-macOS"}.get(
        platform
    )
    if not name or not (ROOT / "settings/bin" / name).is_file():
        print("没有适用于当前平台的管理器，可手动编辑 weights.txt。")
        return
    shutil.copy2(ROOT / "settings/bin" / name, singer)
    if platform == "darwin":
        shutil.copy2(HERE / "Settings.command", singer)
        for f in [name, "Settings.command"]:
            (singer / f).chmod(0o755)


def main():
    if not __debug__:
        raise RuntimeError("请关闭 Python -O 优化以启用完整校验")
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--labels", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--fcpe", type=Path, help="Path to the reference FCPE ONNX model"
    )
    source.add_argument(
        "--autocorrelation",
        action="store_true",
        help="Experimental, not the Quick reference",
    )
    source.add_argument(
        "--features",
        type=Path,
        help="Local FCPE .npz, one [Hz, confidence, power] matrix per clip",
    )
    parser.add_argument("--out", type=Path, default=ROOT / "output")
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists():
        raise FileExistsError(f"{out} 已存在，请先将它移走，或指定新的 --out 目录")
    audio = args.audio or ask("原始录音文件夹（包含 01.wav 至 50.wav）")
    labels = args.labels or ask("官方 mono_label 文件夹（包含 01.lab 至 50.lab）")
    measure = None
    if args.features:
        recipe = Recipe("fcpe-cache")
    elif args.autocorrelation:
        from pitch import measure

        recipe = Recipe("autocorrelation")
    else:
        from fcpe import predictor

        measure = predictor(args.fcpe or ask("fcpe.onnx 文件"))
        recipe = Recipe("fcpe")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        stage = Path(temp) / "output"
        singer = stage / "Singers/Kiritan-CVVC"
        singer.mkdir(parents=True)
        from prepare import prepare
        import bank, numpy as np

        if args.features:
            with np.load(args.features, allow_pickle=False) as cache:
                data = prepare(audio, labels, singer, recipe, cache=cache)
        else:
            data = prepare(audio, labels, singer, recipe, measure=measure)
        bank.build(singer, *data, recipe)
        verify.verify(singer)
        catalog.build(singer)
        recipe.write(stage, singer)
        shutil.copytree(ROOT / "presets", singer / "presets")
        shutil.copyfile(ROOT / "presets/Standard.txt", singer / "weights.txt")
        for f in [
            "builder/Takes.html",
            "settings/Settings.txt",
            "settings/Notices.txt",
            "docs/Guide.md",
            "LICENSE",
        ]:
            shutil.copy2(ROOT / f, singer)
        shutil.copy2(ROOT / "Check.ustx", stage)
        dll = ROOT / "src/bin/Release/net10.0/KiritanCVVC.dll"
        if dll.exists():
            (stage / "Plugins").mkdir()
            shutil.copy2(dll, stage / "Plugins")
        else:
            print("未发现 DLL，仅生成歌手。请按开发文档编译音素器。")
        install_settings(singer, sys.platform)
        stage.rename(out)
    print(f"完成 · {out}。请按 README 安装，含录音的生成目录仅供本机研究。")


if __name__ == "__main__":
    main()
