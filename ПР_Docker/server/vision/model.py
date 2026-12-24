"""Модуль vision: сеть распознавания дорожных знаков (внутренняя часть модуля, не интерфейс).

Тот же код, что в файле model/signs_model.py общих материалов темы и в монолите. PyTorch нужен
только этому модулю: остальные части системы о сети ничего не знают.
"""

import io
import json
import pathlib

import numpy as np
import torch
from PIL import Image, UnidentifiedImageError
from torch import nn

_state = {"model": None}          # загруженная модель: {"net": сеть, "card": паспорт}


def make_cnn(width: int = 32, n_classes: int = 8) -> nn.Sequential:
    """Сеть из итоговой работы Темы 1: [свертка-свертка-пулинг] × 2, свертка, усреднение, полносвязный слой."""
    def block(c_in, c_out):
        return [nn.Conv2d(c_in, c_out, 3, padding=1, bias=False), nn.BatchNorm2d(c_out), nn.ReLU()]

    w = width
    return nn.Sequential(*block(3, w), *block(w, w), nn.MaxPool2d(2),
                         *block(w, 2 * w), *block(2 * w, 2 * w), nn.MaxPool2d(2),
                         *block(2 * w, 4 * w), nn.AdaptiveAvgPool2d(1), nn.Flatten(),
                         nn.Linear(4 * w, n_classes))


def load(weights_path) -> dict:
    """Веса и паспорт модели (файл .json рядом с весами) -> {"net": сеть, "card": паспорт}."""
    weights_path = pathlib.Path(weights_path)
    card = json.loads(weights_path.with_suffix(".json").read_text(encoding="utf-8"))
    net = make_cnn(card["width"], len(card["classes"]))
    net.load_state_dict(torch.load(weights_path, map_location="cpu", weights_only=True))
    net.eval()
    _state["model"] = {"net": net, "card": card}
    return _state["model"]


def current() -> dict:
    """Загруженная модель; если модель не загружена, ошибка с подсказкой."""
    if _state["model"] is None:
        raise RuntimeError("модель не загружена: vision.load_model() вызывается при старте приложения")
    return _state["model"]


def decode_image(data: bytes) -> np.ndarray:
    """Байты PNG или JPEG -> массив uint8 32 × 32 × 3."""
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError):
        raise ValueError("не удалось прочитать изображение: нужен файл PNG или JPEG") from None
    image = image.convert("RGB")
    if image.size != (32, 32):
        image = image.resize((32, 32), Image.Resampling.BILINEAR)
    return np.asarray(image, dtype=np.uint8)


@torch.no_grad()
def classify(data: bytes) -> dict:
    """Байты снимка -> класс знака, уверенность и вероятности всех классов."""
    model = current()
    norm, classes = model["card"]["norm"], model["card"]["classes"]
    mean = torch.tensor(norm["mean"]).view(1, 3, 1, 1)
    std = torch.tensor(norm["std"]).view(1, 3, 1, 1)
    x = torch.from_numpy(decode_image(data)[None].copy()).permute(0, 3, 1, 2).float() / 255.0
    p = torch.softmax(model["net"]((x - mean) / std), dim=1)[0].numpy()
    label = int(np.argmax(p))
    return {"label": label, "label_name": classes[label], "confidence": round(float(p[label]), 4),
            "probabilities": {name: round(float(v), 4) for name, v in zip(classes, p)},
            "model_version": model["card"]["version"]}
