"""Abre foto, vídeo ou link e devolve quadros RGB mais a condição (arquivo original ou cópia de rede social)."""
import ipaddress, socket, urllib.request
from pathlib import Path
from urllib.parse import urlparse

import av
from PIL import Image, ImageOps

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

Image.MAX_IMAGE_PIXELS = 200_000_000
N_QUADROS, MAX_SEGUNDOS, MAX_BYTES = 8, 600, 300_000_000
CAMPOS_CAMERA = (271, 272)  # EXIF Make e Model


class ErroMidia(Exception):
    """Mensagem pronta para mostrar a quem usa."""


def _baixar_direto(url, pasta):
    """Link que já aponta para a foto ou o vídeo; o yt-dlp não baixa foto."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
            if not r.headers.get_content_type().startswith(("image/", "video/")):
                return None
            dados = r.read(MAX_BYTES + 1)
    except OSError:
        return None
    if len(dados) > MAX_BYTES:
        raise ErroMidia("O arquivo desse link passa de 300 MB.")
    alvo = Path(pasta) / "midia"
    alvo.write_bytes(dados)
    return alvo


def baixar(url, pasta):
    p = urlparse(url.strip())
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ErroMidia("Isso não é um link http ou https.")
    try:
        ips = {i[4][0] for i in socket.getaddrinfo(p.hostname, None)}
    except OSError:
        raise ErroMidia(f"Não encontrei o site {p.hostname}.")
    # shortcut: não cobre redirecionamento para rede interna; rever se o programa sair do notebook.
    if any(not ipaddress.ip_address(i.split("%")[0]).is_global for i in ips):
        raise ErroMidia("Link para rede interna não é aceito.")
    if direto := _baixar_direto(p.geturl(), pasta):
        return direto
    import yt_dlp
    op = {"outtmpl": str(Path(pasta) / "midia.%(ext)s"), "format": "bv*[height<=1920]/b/best", "noplaylist": True,
          "playlist_items": "1", "quiet": True, "noprogress": True, "no_warnings": True, "max_filesize": MAX_BYTES, "socket_timeout": 20}
    try:
        with yt_dlp.YoutubeDL(op) as y:
            y.extract_info(url, download=True)
    except Exception as e:
        txt = str(e)
        if any(t in txt.lower() for t in ("login", "rate-limit", "cookies", "private")):
            raise ErroMidia("A rede social não liberou esse link sem login. Salve o vídeo ou a foto e envie o arquivo.")
        raise ErroMidia(f"Não consegui baixar esse link. Envie o arquivo. Detalhe: {txt.split('; please report')[0].split('ERROR: ')[-1][:200]}")
    arqs = [a for a in Path(pasta).glob("midia.*") if a.suffix != ".part"]
    if not arqs:
        raise ErroMidia("O link não trouxe vídeo nem foto, ou passou de 300 MB. Envie o arquivo.")
    return arqs[0]


def _condicao_imagem(im, tamanho):
    ex = im.getexif()
    if any(ex.get(c) for c in CAMPOS_CAMERA):
        return "original", "tem dados da câmera"
    if max(im.size) > 1600 and tamanho * 8 / (im.width * im.height) > 1.2:
        return "original", "alta resolução e pouca compressão"
    return "rede", "sem dados de câmera e com tamanho ou compressão de rede social"


def abrir(caminho, veio_de_link=False):
    caminho = Path(caminho)
    try:
        with Image.open(caminho) as orig:  # fecha o arquivo: no Windows, aberto ele não pode ser apagado
            cond, por = _condicao_imagem(orig, caminho.stat().st_size)
            im = ImageOps.exif_transpose(orig).convert("RGB")
        if min(im.size) < 64:
            raise ErroMidia("Imagem pequena demais para analisar (menos de 64 pixels).")
        return {"tipo": "imagem", "quadros": [(0.0, im)], "largura": im.width, "altura": im.height,
                "condicao": "rede" if veio_de_link else cond, "por": "veio de link" if veio_de_link else por}
    except (OSError, Image.DecompressionBombError):
        pass
    try:
        return _video(caminho, veio_de_link)
    except (av.error.FFmpegError, StopIteration, ValueError):
        raise ErroMidia("Não consegui abrir como foto nem como vídeo.")


def _video(caminho, veio_de_link):
    with av.open(str(caminho)) as c:
        if not c.streams.video:
            raise ErroMidia("O arquivo não tem imagem, só áudio.")
        v = c.streams.video[0]
        dur = float(c.duration / av.time_base) if c.duration else float((v.duration or 0) * v.time_base)
        if dur > MAX_SEGUNDOS:
            raise ErroMidia("Vídeo com mais de 10 minutos. Corte o trecho que interessa.")
        giro, alvos, quadros = None, [dur * (i + .5) / N_QUADROS for i in range(N_QUADROS)], []
        for alvo in alvos:
            c.seek(int(alvo / v.time_base) + (v.start_time or 0), stream=v)
            for q in c.decode(v):
                t = float((q.pts or 0) - (v.start_time or 0)) * float(v.time_base)
                if t >= alvo - 0.05:
                    giro = q.rotation if giro is None else giro
                    im = q.to_image()
                    quadros.append((round(t, 2), im.rotate(giro, expand=True) if giro else im))
                    break
        if not quadros:
            raise ErroMidia("Não consegui ler os quadros do vídeo.")
        w, h = quadros[0][1].size
        fps = float(v.average_rate or 30)
        bpp = caminho.stat().st_size * 8 / max(dur, .1) / (w * h * fps)
        marcas = " ".join(c.metadata.keys()).lower()
    if veio_de_link:
        cond, por = "rede", "veio de link"
    elif "com.android" in marcas or "com.apple" in marcas:
        cond, por = "original", "tem dados do celular"
    elif min(w, h) > 720 and bpp > 0.06:
        cond, por = "original", "resolução e bitrate altos"
    else:
        cond, por = "rede", "resolução ou bitrate de rede social"
    return {"tipo": "video", "quadros": quadros, "largura": w, "altura": h, "duracao": round(dur, 1),
            "condicao": cond, "por": por}
