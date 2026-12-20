import argparse
import sys
from pathlib import Path

from .image_io import read_rgb, write_images
from .pipeline import PageNotFoundError, scan_document


def _point(value: str) -> tuple[float, float]:
    try:
        x, y = value.split(",")
        return float(x), float(y)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Gunakan format x,y untuk setiap sudut.") from error


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Pindai halaman dari foto kamera.",
        epilog="Buka antarmuka desktop dengan python -m dokumen_kamera gui.",
    )
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["gui"]:
        try:
            from .gui import main as launch_gui
        except ModuleNotFoundError as error:
            if error.name != "PySide6":
                raise
            parser.exit(1, 'Pasang dependensi desktop dengan python -m pip install -e ".[gui]"\n')
        return launch_gui()

    parser.add_argument("input", type=Path, help="Path foto sumber")
    parser.add_argument("output", type=Path, help="Path citra hasil, misalnya hasil.png")
    region = parser.add_mutually_exclusive_group()
    region.add_argument(
        "--corners", nargs=4, type=_point, metavar="X,Y",
        help="Sudut manual berurutan kiri atas, kanan atas, kanan bawah, kiri bawah",
    )
    region.add_argument("--full-frame", action="store_true", help="Gunakan seluruh foto tanpa koreksi perspektif")
    parser.add_argument("--mode", choices=["binary", "gray"], default="binary", help="Mode keluaran (binary)")
    parser.add_argument("--block-size", type=int, help="Ukuran jendela ambang lokal yang ganjil (otomatis)")
    parser.add_argument("--offset", type=float, default=10, help="Offset ambang lokal (10)")
    parser.add_argument("--stages", type=Path, help="Folder untuk citra perspektif dan normalisasi")
    args = parser.parse_args(argv)

    try:
        result = scan_document(
            read_rgb(args.input),
            corners=args.corners,
            full_frame=args.full_frame,
            mode=args.mode,
            block_size=args.block_size,
            offset=args.offset,
        )
        outputs = [(args.output, result.image)]
        if args.stages is not None:
            outputs.extend([
                (args.stages / "01-perspektif.png", result.rectified),
                (args.stages / "02-normalisasi.png", result.normalized),
            ])
        write_images(args.input, outputs)
    except PageNotFoundError as error:
        parser.exit(1, f"{parser.prog}: {error} Gunakan --corners atau --full-frame.\n")
    except (ValueError, OSError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")

    print(f"Citra hasil disimpan di {args.output}")
    return 0
