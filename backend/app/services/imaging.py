import io
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image
from pydicom import dcmread

Image.MAX_IMAGE_PIXELS = 100_000_000
MAX_DIMENSION = 8000
MAX_PIXELS = 100_000_000
ALLOWED_EXTENSIONS = {".dcm", ".png", ".jpg", ".jpeg"}


class UploadValidationError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


@dataclass
class ValidatedImage:
    file_format: str
    mime_type: str
    width: int
    height: int
    pixel_readable: bool


def validate_upload(filename: str, data: bytes) -> ValidatedImage:
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise UploadValidationError(415, "Unsupported file type. Use DICOM, PNG or JPEG.")
    if not data:
        raise UploadValidationError(400, "Uploaded file is empty.")

    if extension == ".dcm":
        if len(data) < 132 or data[128:132] != b"DICM":
            raise UploadValidationError(415, "File is not a valid DICOM image.")
        try:
            dataset = dcmread(io.BytesIO(data))
        except Exception:
            raise UploadValidationError(422, "Corrupted DICOM file.")
        rows = int(getattr(dataset, "Rows", 0) or 0)
        cols = int(getattr(dataset, "Columns", 0) or 0)
        if (
            rows <= 0
            or cols <= 0
            or rows > MAX_DIMENSION
            or cols > MAX_DIMENSION
            or rows * cols > MAX_PIXELS
        ):
            raise UploadValidationError(422, "DICOM dimensions are invalid or too large.")
        readable = True
        try:
            dataset.pixel_array
        except Exception:
            readable = bool(getattr(dataset, "PixelData", None))
            if not readable:
                raise UploadValidationError(422, "DICOM pixel data is missing or unreadable.")
        return ValidatedImage("dcm", "application/dicom", cols, rows, readable)

    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt = probe.format
            width, height = probe.size
            if fmt not in ("PNG", "JPEG"):
                raise UploadValidationError(415, "Unsupported image format. Use PNG or JPEG.")
            if (
                width <= 0
                or height <= 0
                or width > MAX_DIMENSION
                or height > MAX_DIMENSION
                or width * height > MAX_PIXELS
            ):
                raise UploadValidationError(422, "Image dimensions are invalid or too large.")
            expected = "PNG" if extension == ".png" else "JPEG"
            if fmt != expected:
                raise UploadValidationError(415, "File content does not match its extension.")
            probe.verify()
    except UploadValidationError:
        raise
    except Image.DecompressionBombError:
        raise UploadValidationError(422, "Image is too large to process safely.")
    except Exception:
        raise UploadValidationError(415, "File is not a valid image or is corrupted.")

    mime_type = "image/png" if fmt == "PNG" else "image/jpeg"
    return ValidatedImage(
        "png" if fmt == "PNG" else "jpeg",
        mime_type,
        width,
        height,
        True,
    )


def create_processed(data: bytes, file_format: str) -> bytes:
    buffer = io.BytesIO()
    if file_format == "dcm":
        dataset = dcmread(io.BytesIO(data))
        array = dataset.pixel_array
        if array.ndim == 3:
            array = array[:, :, 0] if array.shape[2] in (3, 4) else array.reshape(
                array.shape[0], array.shape[1]
            )
        array = array.astype(np.float32)
        low, high = float(array.min()), float(array.max())
        if high == low:
            array = np.zeros_like(array)
        else:
            array = (array - low) / (high - low) * 255.0
        Image.fromarray(array.astype(np.uint8), mode="L").save(buffer, format="PNG")
    else:
        with Image.open(io.BytesIO(data)) as image:
            grayscale = image.convert("L")
            grayscale.thumbnail((1024, 1024))
            grayscale.save(buffer, format="PNG")
    return buffer.getvalue()