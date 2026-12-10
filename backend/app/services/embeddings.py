"""Text (384-d) and Image (128-d) embedding generation and cosine similarity."""

import hashlib
import math
import re
from pathlib import Path
from typing import List, Optional

import numpy as np
from PIL import Image

from app.core.config import get_settings

settings = get_settings()

TEXT_DIM = 384
IMAGE_DIM = 128

# Synonym expansion improves local embedding recall for lost/found descriptions
SYNONYMS = {
    "iphone": "phone smartphone mobile apple",
    "smartphone": "phone mobile",
    "billfold": "wallet cardholder",
    "rucksack": "backpack bag",
    "backpack": "bag rucksack",
    "earbuds": "airpods headphones",
    "airpods": "earbuds headphones apple",
    "macbook": "laptop apple computer",
    "grey": "gray",
    "crimson": "red",
    "navy": "blue dark",
    "tan": "brown leather",
}


def _normalize(vec: np.ndarray) -> List[float]:
    norm = float(np.linalg.norm(vec))
    if norm < 1e-12:
        return [0.0] * len(vec)
    return (vec / norm).astype(float).tolist()


def _hash_token(token: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    idx = val % dim
    sign = 1.0 if ((val >> 8) & 1) == 0 else -1.0
    return idx, sign


def generate_text_embedding(text: str) -> List[float]:
    """
    Generate a 384-d L2-normalized semantic text embedding.
    Uses deterministic hashed unigrams, bigrams, and char trigrams with synonym expansion.
    """
    clean = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    tokens = [t for t in clean.split() if len(t) > 1]
    expanded: List[str] = []
    for tok in tokens:
        expanded.append(tok)
        if tok in SYNONYMS:
            expanded.extend(SYNONYMS[tok].split())

    vec = np.zeros(TEXT_DIM, dtype=np.float32)
    # Word unigrams (weight 2.0)
    for tok in expanded:
        idx, sign = _hash_token(f"w:{tok}", TEXT_DIM)
        vec[idx] += 2.0 * sign

    # Word bigrams (weight 1.5)
    for i in range(len(tokens) - 1):
        idx, sign = _hash_token(f"b:{tokens[i]}_{tokens[i + 1]}", TEXT_DIM)
        vec[idx] += 1.5 * sign

    # Character trigrams for typo/morphological resilience (weight 0.5)
    for tok in tokens:
        if len(tok) >= 4:
            for j in range(len(tok) - 2):
                idx, sign = _hash_token(f"c:{tok[j:j + 3]}", TEXT_DIM)
                vec[idx] += 0.5 * sign

    return _normalize(vec)


def generate_image_embedding(
    image_paths: List[str],
    fallback_text: str = "",
) -> List[float]:
    """
    Generate a 128-d CLIP-style visual embedding:
    - 64-d quantized 3D RGB color histogram (4x4x4)
    - 16-d 4x4 spatial luminance grid
    - 16-d horizontal/vertical gradient energy
    - 32-d projected semantic visual-text bridge
    """
    vec = np.zeros(IMAGE_DIM, dtype=np.float32)
    used_image = False

    for path in image_paths[:1]:
        p = Path(path)
        if not p.exists():
            continue
        try:
            with Image.open(p) as img:
                rgb = img.convert("RGB").resize((64, 64))
                arr = np.asarray(rgb, dtype=np.float32) / 255.0

                # 64-d RGB color histogram (4x4x4)
                bins = np.clip((arr * 3.99).astype(np.int32), 0, 3)
                flat_bins = bins[:, :, 0] * 16 + bins[:, :, 1] * 4 + bins[:, :, 2]
                hist = np.bincount(flat_bins.ravel(), minlength=64).astype(np.float32)
                hist /= hist.sum() + 1e-6
                vec[0:64] = hist * 2.0

                # 16-d spatial luminance (4x4 grid)
                lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
                grid = lum.reshape(4, 16, 4, 16).mean(axis=(1, 3)).ravel()
                vec[64:80] = grid

                # 16-d gradient energy
                gx = np.abs(np.diff(lum, axis=1, prepend=lum[:, :1]))
                gy = np.abs(np.diff(lum, axis=0, prepend=lum[:1, :]))
                g_mag = np.sqrt(gx**2 + gy**2)
                g_grid = g_mag.reshape(4, 16, 4, 16).mean(axis=(1, 3)).ravel()
                vec[80:96] = g_grid
                used_image = True
        except Exception:
            used_image = False

    # 32-d visual-text bridge (always populated so photo-less lost items can still match)
    if fallback_text:
        clean = re.sub(r"[^a-z0-9\s]", " ", fallback_text.lower())
        for tok in clean.split():
            idx, sign = _hash_token(f"vis:{tok}", 32)
            vec[96 + idx] += (0.8 if used_image else 1.5) * sign

    return _normalize(vec)


def cosine_similarity(vec_a: Optional[List[float]], vec_b: Optional[List[float]]) -> float:
    """Compute cosine similarity clamped to [0.0, 1.0]."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom < 1e-12:
        return 0.0
    sim = float(np.dot(a, b) / denom)
    return max(0.0, min(1.0, sim))
