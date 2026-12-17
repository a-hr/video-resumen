import numpy as np

from resumen.photos.select.dedup import group_duplicates

CFG = {"time_window_s": 30, "cos_near": 0.88, "phash_near": 14, "cos_strict": 0.965, "phash_strict": 6}
FAR_HASHES = ["0000000000000000", "ffffffffffffffff", "00000000ffffffff", "ffffffff00000000", "0f0f0f0f0f0f0f0f"]


def unit(*vecs):
    a = np.array(vecs, dtype=np.float32)
    return a / np.linalg.norm(a, axis=1, keepdims=True)


def emb_with_cos(cos):
    """Dos vectores unitarios con el coseno dado."""
    return unit([1, 0], [cos, np.sqrt(1 - cos**2)])


def test_similar_photos_close_in_time_are_grouped():
    groups = group_duplicates([0, 10], emb_with_cos(0.90), FAR_HASHES[:2], CFG)
    assert groups == [[0, 1]]


def test_similar_photos_far_in_time_are_not_grouped():
    groups = group_duplicates([0, 3600], emb_with_cos(0.90), FAR_HASHES[:2], CFG)
    assert groups == []


def test_nearly_identical_photos_are_grouped_regardless_of_time():
    groups = group_duplicates([0, 3600], emb_with_cos(0.98), FAR_HASHES[:2], CFG)
    assert groups == [[0, 1]]


def test_identical_phash_groups_even_with_different_embeddings():
    groups = group_duplicates([0, 3600], emb_with_cos(0.5), ["abcdabcdabcdabcd"] * 2, CFG)
    assert groups == [[0, 1]]


def test_bursts_chain_into_one_group():
    # 0~1 y 1~2 cercanos en el tiempo; 0 y 2 no se parecen tanto, pero quedan juntos
    e = unit([1, 0, 0], [0.95, 0.31, 0], [0.80, 0.60, 0])
    assert float(e[0] @ e[2]) < CFG["cos_near"]
    groups = group_duplicates([0, 5, 10], e, FAR_HASHES[:3], CFG)
    assert groups == [[0, 1, 2]]


def test_distinct_photos_stay_apart():
    e = unit([1, 0, 0], [0, 1, 0], [0, 0, 1])
    assert group_duplicates([0, 5, 10], e, FAR_HASHES[:3], CFG) == []
