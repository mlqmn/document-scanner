from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageOps


def read_rgb(path: Path) -> NDArray[np.uint8]:
    with Image.open(path) as image:
        oriented = ImageOps.exif_transpose(image)
        if "A" in oriented.getbands() or "transparency" in oriented.info:
            rgba = oriented.convert("RGBA")
            oriented = Image.new("RGB", rgba.size, "white")
            oriented.paste(rgba, mask=rgba.getchannel("A"))
        return np.asarray(oriented.convert("RGB"))


def write_images(source: Path, outputs: list[tuple[Path, NDArray[np.uint8]]]) -> None:
    resolved = {path.resolve() for path, _ in outputs}
    if source.resolve() in resolved or len(resolved) != len(outputs):
        raise ValueError("Gunakan path terpisah untuk foto sumber dan setiap hasil.")
    formats = Image.registered_extensions()
    for path, _ in outputs:
        if formats.get(path.suffix.lower()) not in {"PNG", "JPEG", "TIFF", "BMP"}:
            raise ValueError(f"Gunakan ekstensi PNG, JPEG, TIFF, atau BMP untuk {path.name}.")
    pending = []
    try:
        for path, pixels in outputs:
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                pending.append((Path(stream.name), path))
                Image.fromarray(pixels).save(stream, format=formats[path.suffix.lower()])
        for temporary, path in pending:
            temporary.replace(path)
    finally:
        for temporary, _ in pending:
            temporary.unlink(missing_ok=True)
