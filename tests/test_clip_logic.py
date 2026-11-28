"""CLIP code-path test with a stand-in backend.

Real CLIP weights cannot be downloaded in the test environment, so this test replaces the
transformers model/processor and torch with a tiny numpy stand-in whose embeddings are
constructed so that each prompt group is orthogonal. It verifies Samriddhi's own logic around
CLIP – prompt aggregation, softmax over categories + "irrelevant", mismatch and irrelevant-image
flags, result labelling – NOT the accuracy of the real CLIP model.
"""
import contextlib

import pytest

np = pytest.importorskip("numpy")
from PIL import Image

from backend.ai import classifier
from backend.config import Config


class T:
    def __init__(self, a): self.a = np.asarray(a, dtype=float)
    def norm(self, dim=-1, keepdim=True): return T(np.linalg.norm(self.a, axis=dim, keepdims=keepdim))
    def __truediv__(self, o): return T(self.a / (o.a if isinstance(o, T) else o))
    def __matmul__(self, o): return T(self.a @ o.a)
    def __rmul__(self, s): return T(s * self.a)
    __mul__ = __rmul__
    @property
    def T(self): return T(self.a.T)
    def __getitem__(self, i): return T(self.a[i])
    def tolist(self): return self.a.tolist()


class FakeTorch:
    @staticmethod
    def no_grad(): return contextlib.nullcontext()


def groups():
    g = [("cat", c) for c, ps in classifier.CLIP_PROMPTS.items() for _ in ps]
    g += [("irrelevant", "x") for _ in classifier.IRRELEVANT_PROMPTS]
    g += [("hazard", lvl) for lvl, ps in classifier.HAZARD_PROMPTS.items() for _ in ps]
    keys = sorted(set(g), key=g.index)
    return g, keys


class FakeProcessor:
    def __call__(self, text=None, images=None, **_):
        return {"text": text} if text is not None else {"images": images}


class FakeModel:
    target = "water_leakage"
    class logit_scale:  # noqa: N801
        @staticmethod
        def exp(): return 100.0

    def get_text_features(self, text):
        g, keys = groups()
        m = np.zeros((len(text), len(keys)))
        for i, grp in enumerate(g):
            m[i, keys.index(grp)] = 1.0
        return T(m)

    def get_image_features(self, images):
        _, keys = groups()
        v = np.zeros((1, len(keys)))
        v[0, keys.index(("irrelevant", "x") if self.target == "irrelevant" else ("cat", self.target))] = 1.0
        v[0, keys.index(("hazard", "minor"))] = 0.3
        return T(v)


def _engine():
    e = classifier.ClipEngine()
    e.torch, e.model, e.processor = FakeTorch, FakeModel(), FakeProcessor()
    e._prepare_text()
    return e


def run(target, selected, monkeypatch):
    e = _engine()
    e.model.target = target
    monkeypatch.setattr(classifier, "clip_engine", e)
    monkeypatch.setattr(Config, "AI_MODE", "auto")
    img = Image.new("RGB", (400, 300), (120, 130, 140))
    for x in range(0, 400, 20):
        img.paste((x % 255, 80, 200), (x, 0, x + 10, 300))
    return classifier.analyze(title="Problem", description="please check", selected_category=selected,
                              images=[("p.jpg", img, None, "s")])


def test_clip_path_agrees_with_selection(monkeypatch):
    r = run("water_leakage", "water_leakage", monkeypatch)
    assert r["method"] == "clip" and r["model"] == Config.CLIP_MODEL
    assert r["suggested_category"] == "water_leakage" and r["confidence"] > 0.9
    assert r["image_relevant"] is True and not r["mismatch"]["image_vs_selected"]


def test_clip_path_flags_mismatch(monkeypatch):
    r = run("sewage", "lift", monkeypatch)
    codes = [f["code"] for f in r["flags"]]
    assert r["suggested_category"] == "sewage" and "IMAGE_CATEGORY_MISMATCH" in codes
    assert r["needs_admin_attention"]


def test_clip_path_flags_irrelevant_image(monkeypatch):
    r = run("irrelevant", "water_leakage", monkeypatch)
    assert r["image_relevant"] is False
    assert "IRRELEVANT_IMAGE" in [f["code"] for f in r["flags"]]
