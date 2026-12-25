"""Ajusta a calibração a partir dos valores brutos e mede o erro fora da amostra.

Entrada: brutos.json, lista de {"tipo","condicao","y","fonte","grupo","brutos"}, um valor bruto por detector.
Saída: aidetector/calibracao.json e avaliacao/RESULTADOS.md."""
import json, sys, warnings
from datetime import date
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

RAIZ = Path(__file__).parent
NOMES = {"cameras": "câmeras e celulares", "imagenet": "ImageNet", "gptimg2_a": "GPT Image 2, coleção A", "gptimg2_b": "GPT Image 2, coleção B",
         "nanobanana": "Nano Banana", "cotracker": "CoTracker", "sam2": "SAM 2", "intel": "Intel", "immich": "Immich", "omnihuman": "OmniHuman",
         "selfforcing": "Self-Forcing", "sora2": "Sora 2", "veo3": "Veo 3", "wan22": "Wan 2.2"}
warnings.filterwarnings("ignore")


def ajustar(x, y):
    m = LogisticRegression(class_weight="balanced", C=1.0).fit(x, y)
    return [round(float(v), 4) for v in (m.intercept_[0], *m.coef_[0])]


def prob(x, coef):
    return 1 / (1 + np.exp(-np.clip(coef[0] + x @ np.array(coef[1:]), -60, 60)))


def wilson(k, n):
    z, p = 1.96, k / n
    c, d = p + z * z / (2 * n), z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - d) / (1 + z * z / n), (c + d) / (1 + z * z / n)


def ece(p, y, peso, k=10):
    b = np.minimum((p * k).astype(int), k - 1)
    return float(sum(peso[b == i].sum() / peso.sum() * abs(np.average(p[b == i], weights=peso[b == i]) - np.average(y[b == i], weights=peso[b == i]))
                     for i in range(k) if (b == i).any()))


def bloco(L, rng):
    x, y = np.array([l["brutos"] for l in L]), np.array([l["y"] for l in L])
    g, f = np.array([l["grupo"] for l in L]), np.array([l["fonte"] for l in L])
    fora = np.zeros(len(x))
    for tr, te in StratifiedGroupKFold(5, shuffle=True, random_state=0).split(x, y, g):
        fora[te] = prob(x[te], ajustar(x[tr], y[tr]))
    grupos, boot = np.unique(g), []
    idx = {u: np.flatnonzero(g == u) for u in grupos}
    while len(boot) < 100:
        s = np.concatenate([idx[u] for u in rng.choice(grupos, len(grupos))])
        if len(set(y[s])) == 2:
            boot.append(ajustar(x[s], y[s]))
    # Fonte inteira fora do ajuste: mede o que acontece com um gerador ou uma câmera que a calibração não viu.
    por_fonte = {}
    for u in np.unique(f):
        te, tr = f == u, f != u
        if len(set(y[tr])) == 2:
            por_fonte[u] = float(((prob(x[te], ajustar(x[tr], y[tr])) >= .5) == y[te]).mean())
    r, i = y == 0, y == 1
    peso = np.where(i, .5 / i.sum(), .5 / r.sum())
    corte = np.quantile(fora[r], .95)
    h = lambda p: np.histogram(p, 20, (0, 1))[0].tolist()
    return {"coef": ajustar(x, y), "boot": boot, "n_real": int(r.sum()), "n_ia": int(i.sum()), "auc": round(roc_auc_score(y, fora), 4),
            "sens": round(float((fora[i] >= .5).mean()), 4), "esp": round(float((fora[r] < .5).mean()), 4),
            "sens95": round(float((fora[i] > corte).mean()), 4), "brier": round(float((peso * (fora - y) ** 2).sum()), 4),
            "ece": round(ece(fora, y, peso), 4), "reais": h(fora[r]), "gerados": h(fora[i]),
            "por_fonte": {NOMES.get(u, u): [round(v, 3), int((f == u).sum()), int(y[f == u][0])] for u, v in por_fonte.items()}}


def main(entrada, modelos):
    T, rng = json.loads(Path(entrada).read_text()), np.random.default_rng(0)
    blocos = {}
    for t in ("imagem", "video"):
        for c in ("original", "rede"):
            blocos[f"{t}_{c}"] = bloco([l for l in T if (l["tipo"], l["condicao"]) == (t, c)], rng)
    pc = lambda v: f"{v * 100:.0f}%"
    ic = lambda p, n: "{} ({} a {})".format(pc(p), *map(pc, wilson(p * n, n)))
    md = [f"# Erro medido, {date.today():%d/%m/%Y}", "", f"Detectores: {', '.join(modelos)}. Validação cruzada de 5 partes, separada por cena. Corte em 50%. IC95 de Wilson.", "",
          "| Material | Reais | Gerados | AUC | Sensibilidade | Especificidade | Sens. com espec. 95% | Brier | Erro de calibração |", "|---|---|---|---|---|---|---|---|---|"]
    for n, b in blocos.items():
        md.append(f"| {n.replace('_', ', ')} | {b['n_real']} | {b['n_ia']} | {b['auc']:.2f} | {ic(b['sens'], b['n_ia'])} | {ic(b['esp'], b['n_real'])} | {pc(b['sens95'])} | {b['brier']:.3f} | {b['ece']:.3f} |")
    md += ["", "## Acerto em cada fonte, com a fonte inteira fora da calibração", "", "| Material | Fonte | Classe | n | Acerto |", "|---|---|---|---|---|"]
    for n, b in blocos.items():
        md += [f"| {n.replace('_', ', ')} | {u} | {'gerado' if y else 'real'} | {k} | {pc(v)} |" for u, (v, k, y) in b["por_fonte"].items()]
    (RAIZ / "RESULTADOS.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (RAIZ.parent / "aidetector" / "calibracao.json").write_text(
        json.dumps({"modelos": modelos, "data": date.today().isoformat(), "blocos": blocos}, ensure_ascii=False), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
