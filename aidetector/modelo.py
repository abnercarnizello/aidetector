"""Detector de imagem em ONNX. Os pesos ficam fora do repositório e são conferidos por SHA-256."""
import hashlib, json, os, sys, urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

PASTA = Path(os.environ.get("AIDETECTOR_PESOS", Path.home() / ".aidetector"))
MODELOS = json.loads((Path(__file__).parent / "modelos.json").read_text(encoding="utf-8"))


def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def garantir(nome):
    m, destino = MODELOS[nome], PASTA / f"{nome}.onnx"
    if destino.exists() and destino.stat().st_size == m["bytes"]:
        return destino
    PASTA.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix(".parcial")
    print(f"Baixando {m['titulo']} ({m['bytes'] // 1_000_000} MB, uma vez só)...", file=sys.stderr)
    with urllib.request.urlopen(m["url"], timeout=60) as r, open(parcial, "wb") as f:
        while b := r.read(1 << 20):
            f.write(b)
    if _sha(parcial) != m["sha256"]:
        parcial.unlink()
        raise RuntimeError(f"O arquivo de pesos de {nome} não confere com o SHA-256 esperado. Nada foi instalado.")
    parcial.replace(destino)
    return destino


class Detector:
    def __init__(self, nome):
        import onnxruntime as ort
        self.nome, self.m = nome, MODELOS[nome]
        op = ort.SessionOptions()
        op.log_severity_level = 3
        self.s = ort.InferenceSession(str(garantir(nome)), op, providers=["CPUExecutionProvider"])
        self.entrada = self.s.get_inputs()[0].name

    def _preparar(self, im):
        z = self.m["lado"]
        if self.m["encaixe"] == "esticar":
            im = im.resize((z, z), Image.BICUBIC)
        else:  # lado menor em "redimensiona" e recorte central
            lado = self.m.get("redimensiona", z)
            k = lado / min(im.size)
            im = im.resize((max(z, round(im.width * k)), max(z, round(im.height * k))), Image.BICUBIC)
            e, t = (im.width - z) // 2, (im.height - z) // 2
            im = im.crop((e, t, e + z, t + z))
        x = (np.asarray(im, np.float32) / 255 - np.array(self.m["media"], np.float32)) / np.array(self.m["desvio"], np.float32)
        return x.transpose(2, 0, 1)[None].astype(np.float32)

    def bruto(self, im):
        """Log-chance de IA segundo o modelo, ainda sem calibração."""
        y = self.s.run(None, {self.entrada: self._preparar(im)})[0].reshape(-1).astype(float)
        if self.m["saida"] == "logit":
            return float(y[0])
        i = self.m["indice_ia"]
        if self.m["saida"] == "prob":
            p = float(np.clip(y[i], 1e-7, 1 - 1e-7))
            return float(np.log(p / (1 - p)))
        return float(y[i] - np.logaddexp.reduce(np.delete(y, i)))

