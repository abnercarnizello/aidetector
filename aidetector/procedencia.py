"""Sinais que o próprio arquivo declara: assinatura C2PA, etiqueta AIGC, IPTC e prompt em PNG."""
import json, os, re, sys, urllib.request
from pathlib import Path

IA = ("trainedalgorithmicmedia",)
CAMERA = ("digitalcapture", "computationalcapture")
CONFIANCA = Path(os.environ.get("AIDETECTOR_PESOS", Path.home() / ".aidetector")) / "c2pa-confianca.pem"
LISTA = "https://raw.githubusercontent.com/c2pa-org/conformance-public/main/trust-list/C2PA-TRUST-LIST.pem"


def preparar():
    """Baixa uma vez a lista pública de emissores C2PA. Sem ela, assinatura íntegra vale 95% em vez de 99%."""
    if CONFIANCA.exists():
        return
    try:
        with urllib.request.urlopen(LISTA, timeout=20) as r:
            dados = r.read(5_000_000)
        if b"BEGIN CERTIFICATE" not in dados:
            raise ValueError("conteúdo inesperado")
        CONFIANCA.parent.mkdir(parents=True, exist_ok=True)
        CONFIANCA.write_bytes(dados)
    except (OSError, ValueError) as e:
        print(f"Lista de emissores C2PA indisponível ({e}). Sigo sem ela.", file=sys.stderr)


def _c2pa(caminho):
    try:
        import c2pa
    except ImportError:
        return {"estado": "não verificado", "detalhe": "biblioteca c2pa-python ausente"}
    try:
        ctx = None
        if CONFIANCA.exists():
            ctx = c2pa.Context(c2pa.Settings.from_dict(
                {"trust": {"trust_anchors": CONFIANCA.read_text()}, "verify": {"verify_trust": True}}))
        with c2pa.Reader(str(caminho), context=ctx) as r:
            loja, estado = json.loads(r.json()), str(r.get_validation_state()).lower()
            falhas = {x["code"] for x in (loja.get("validation_results") or {}).get("activeManifest", {}).get("failure", [])}
            # Conteúdo íntegro, só o certificado não confere hoje: assinaturas antigas do Google chegam assim.
            if estado == "invalid" and falhas <= {"signingCredential.untrusted", "signingCredential.expired"}:
                estado = "valid"
    except Exception as e:
        if "ManifestNotFound" in f"{type(e).__name__}{e}" or "JumbfNotFound" in f"{type(e).__name__}{e}":
            return {"estado": "ausente"}
        if "NotSupported" in f"{type(e).__name__}{e}":
            return {"estado": "não verificado", "detalhe": "formato sem suporte a C2PA"}
        return {"estado": "não verificado", "detalhe": str(e)[:160]}
    manif = loja.get("manifests", {}).get(loja.get("active_manifest"), {})
    achar = lambda o: set(re.findall(r"digitalsourcetype/(\w+)", json.dumps(o).lower()))
    tipos, herdados = achar(manif), achar(loja)
    return {"estado": estado, "emissor": (manif.get("signature_info") or {}).get("issuer"),
            "programa": manif.get("claim_generator") or str((manif.get("claim_generator_info") or [{}])[0].get("name", "")),
            "tipos": sorted(tipos), "herdados": sorted(herdados - tipos)}


def _bytes_interessantes(caminho, limite=8_000_000):
    """Cabeçalho e cauda: MP4 guarda metadados numa ponta ou na outra."""
    with open(caminho, "rb") as f:
        ini = f.read(limite)
        f.seek(0, 2)
        tam = f.tell()
        if tam <= limite:
            return ini
        f.seek(max(limite, tam - limite))
        return ini + f.read()


def ler(caminho):
    """Devolve {"sinais": [...], "fixa": None | {"score", "motivo"}, "editado": bool}."""
    c, bruto = _c2pa(caminho), _bytes_interessantes(caminho)
    sinais, fixa, editado = [], None, False

    if c["estado"] in ("valid", "trusted"):
        quem = c.get("emissor") or "emissor não identificado"
        confia = c["estado"] == "trusted"
        nota = "" if confia else " (certificado vencido ou fora da lista pública)"
        if any(t in IA for t in c["tipos"]):
            sinais.append({"nome": "C2PA", "achado": f"assinado como gerado por IA: {quem}{nota}"})
            fixa = {"score": 0.99 if confia else 0.95, "motivo": f"assinatura C2PA de {quem} declara conteúdo gerado por IA"}
        elif any("compositewithtrained" in t for t in c["tipos"]) or any("trainedalgorithmic" in t for t in c["herdados"]):
            editado = True
            sinais.append({"nome": "C2PA", "achado": f"assinado como editado com IA: {quem}{nota}"})
        elif confia and any(t in CAMERA for t in c["tipos"]):
            sinais.append({"nome": "C2PA", "achado": f"assinado na captura pela câmera: {quem}"})
            fixa = {"score": 0.03, "motivo": f"assinatura C2PA de captura por câmera, emissor {quem}"}
        else:
            sinais.append({"nome": "C2PA", "achado": f"assinatura válida sem declaração de IA: {quem}{nota}"})
    elif c["estado"] == "invalid":
        sinais.append({"nome": "C2PA", "achado": "assinatura inválida: o arquivo mudou depois de assinado"})
    else:
        sinais.append({"nome": "C2PA", "achado": c.get("detalhe") or "sem assinatura"})

    declarado = None
    if b"AIGC" in bruto and re.search(rb'"Label"\s*:\s*"?[123]"?.{0,40}"?(ContentProducer|ProduceID)', bruto, re.S | re.I):
        declarado = "etiqueta chinesa AIGC"
    elif re.search(rb"digitalsourcetype/trainedAlgorithmicMedia", bruto) and c["estado"] in ("ausente", "não verificado"):
        declarado = "IPTC trainedAlgorithmicMedia"
    elif bruto[:4] == b"\x89PNG" and re.search(rb"(tEXt|iTXt)(parameters|prompt|workflow)\x00", bruto):
        declarado = "prompt de Stable Diffusion ou ComfyUI no PNG"
    sinais.append({"nome": "Metadados", "achado": declarado or "nenhuma declaração de IA"})
    if declarado and not fixa:
        fixa = {"score": 0.95, "motivo": f"o arquivo se declara gerado por IA ({declarado}); metadado é editável"}
    return {"sinais": sinais, "fixa": fixa, "editado": editado}
