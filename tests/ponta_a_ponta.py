"""Teste do programa aberto, com os modelos de verdade: python tests/ponta_a_ponta.py SAIDA_DO_PROGRAMA

Baixa cada arquivo do endereço de origem e compara com o score obtido no Linux, onde a calibração foi feita."""
import io, json, re, sys, time, urllib.error, urllib.request
from pathlib import Path

RAIZ = Path(__file__).parent.parent
ESPERADO = {  # id em avaliacao/lista.json: (tipo, score)
    "i0411.jpg": ("imagem", .177), "i0165.jpg": ("imagem", .994), "v366.mp4": ("video", .017), "v161.mp4": ("video", .940),
    "v193.mp4": ("video", .95), "v253.mp4": ("video", .95)}  # os dois últimos: assinatura C2PA e etiqueta AIGC


def abrir(url, corpo=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, corpo), timeout=600) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main(saida):
    fim = time.time() + 900
    while len(e := re.findall(r"http://[\d.]+:\d+/\?k=[\w-]+", saida.read_text(errors="replace"))) < 2:
        if time.time() > fim:
            sys.exit("o programa não mostrou os dois endereços")
        time.sleep(2)
    for u in e:  # o segundo é o que o celular abre
        st, pagina = abrir(u)
        assert st == 200 and b"<title>aidetector</title>" in pagina, (u, st)
        print("página aberta em", u.split("?")[0])
    base, k = e[0].split("?")
    url = {i["id"]: i["url"] for i in json.loads((RAIZ / "avaliacao" / "lista.json").read_text(encoding="utf-8"))}
    falhas = 0

    def conferir(nome, rota, corpo, tipo, alvo, folga=.03):
        nonlocal falhas
        t = time.time()
        st, r = abrir(f"{base}{rota}?{k}", corpo)
        r = json.loads(r)
        ok = st == 200 and r["tipo"] == tipo and abs(r["score"] - alvo) <= folga
        falhas += not ok
        print("ok   " if ok else "FALHA", nome, st, r.get("erro") or f"{r['score']:.3f}, esperado {alvo:.3f}, {r['sinais'][0]['achado']}", f"{time.time() - t:.1f} s")

    for i, (tipo, alvo) in ESPERADO.items():
        dados = abrir(url[i])[1]
        conferir(i, "arquivo", dados, tipo, alvo)
        if i == "i0411.jpg":
            from PIL import Image
            from pillow_heif import register_heif_opener
            register_heif_opener()
            b = io.BytesIO()
            Image.open(io.BytesIO(dados)).save(b, "HEIF", quality=95)
            conferir("a mesma foto em HEIC", "arquivo", b.getvalue(), "imagem", alvo, .4)
    conferir("link direto", "link", url["i0165.jpg"].encode(), "imagem", .994)
    st, r = abrir(f"{base}mapa?{k}", b"")
    assert st == 200 and len(sum(json.loads(r)["celulas"], [])) == 25, st
    st, r = abrir(f"{base}link?{k}", b"https://example.com/")
    assert st == 422, (st, r)
    print("mapa e recusa de link sem mídia: ok")
    sys.exit(falhas)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
