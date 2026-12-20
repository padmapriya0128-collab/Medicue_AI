import io

import numpy as np
from PIL import Image
from pydicom import dcmread

from app.models.user import Scan
from app.services.storage import get_storage


def _normalize_array(array: np.ndarray) -> np.ndarray:
    if array.ndim == 4:
        array = array[0]
    if array.ndim == 3 and array.shape[-1] in (3, 4):
        array = array[:, :, 0]
    if array.ndim != 2:
        raise ValueError("Unsupported image dimensions.")
    if array.dtype != np.uint8:
        low, high = float(array.min()), float(array.max())
        if high == low:
            array = np.zeros(array.shape, dtype=np.uint8)
        else:
            array = ((array - low) / (high - low) * 255.0).astype(np.uint8)
    return array


def prepare_scan_array(scan: Scan, input_size: int) -> np.ndarray:
    """Load a scan's original file and return a normalized grayscale array."""
    data = get_storage().read(scan.storage_key)
    if scan.file_format == "dcm":
        dataset = dcmread(io.BytesIO(data))
        array = _normalize_array(dataset.pixel_array)
        image = Image.fromarray(array)
    else:
        with Image.open(io.BytesIO(data)) as image:
            image = image.convert("L")
        image = image.resize((input_size, input_size), Image.BILINEAR)
        array = np.asarray(image, dtype=np.uint8)
    image = Image.fromarray(array).resize((input_size, input_size), Image.BILINEAR)
    normalized = np.asarray(image, dtype=np.float32) / 255.0
    return normalized[..., None]