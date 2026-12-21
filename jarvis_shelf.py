"""Conversoes da Shelf: solta o arquivo na ilha e pede por voz.

"converte esse arquivo pra PDF"  imagem -> PDF, texto -> PDF
"converte pra PNG/JPG/WEBP"      imagem -> imagem (PySide6, ja embutido)
"comprime esse arquivo"          qualquer arquivo -> .zip
O resultado nasce ao lado do original, nunca apaga nem sobrescreve o original.
Autoteste: python jarvis_shelf.py --autoteste
"""
import os
import zipfile

EXT_IMAGEM = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
EXT_TEXTO = {".txt", ".md", ".csv", ".log", ".json"}


def _destino(caminho: str, ext: str) -> str:
    base = os.path.splitext(caminho)[0]
    alvo = base + ext
    n = 1
    while os.path.exists(alvo):
        alvo = f"{base} ({n}){ext}"
        n += 1
    return alvo


def converter(caminho: str, formato: str):
    """Devolve (ok, caminho_novo_ou_erro)."""
    formato = (formato or "").lower().strip().lstrip(".")
    if not os.path.isfile(caminho):
        return False, "Nao achei esse arquivo."
    ext = os.path.splitext(caminho)[1].lower()
    try:
        if formato == "zip":
            alvo = _destino(caminho, ".zip")
            with zipfile.ZipFile(alvo, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(caminho, os.path.basename(caminho))
            return True, alvo
        if formato == "pdf":
            alvo = _destino(caminho, ".pdf")
            if ext in EXT_IMAGEM:
                return _imagem_pdf(caminho, alvo)
            if ext in EXT_TEXTO:
                from jarvis_reuniao import _pdf_simples
                _pdf_simples(alvo, open(caminho, encoding="utf-8", errors="replace").read())
                return True, alvo
            return False, f"Nao sei converter {ext} para PDF ainda."
        if formato in ("png", "jpg", "jpeg", "webp", "bmp"):
            if ext not in EXT_IMAGEM:
                return False, f"So converto imagem para {formato.upper()}."
            alvo = _destino(caminho, "." + ("jpg" if formato == "jpeg" else formato))
            from PySide6.QtGui import QImage
            img = QImage(caminho)
            if img.isNull() or not img.save(alvo):
                return False, "Nao consegui ler essa imagem."
            return True, alvo
        return False, f"Nao conheco o formato {formato}."
    except Exception as e:  # noqa: BLE001
        return False, f"Deu erro convertendo: {str(e)[:80]}"


def _imagem_pdf(caminho, alvo):
    from PySide6.QtGui import QImage, QPainter, QPdfWriter, QPageSize
    img = QImage(caminho)
    if img.isNull():
        return False, "Nao consegui ler essa imagem."
    escritor = QPdfWriter(alvo)
    escritor.setPageSize(QPageSize(QPageSize.A4))
    pintor = QPainter(escritor)
    area = pintor.viewport()
    escalada = img.scaled(area.size(), 1)  # KeepAspectRatio
    pintor.drawImage((area.width() - escalada.width()) // 2,
                     (area.height() - escalada.height()) // 2, escalada)
    pintor.end()
    return (True, alvo) if os.path.getsize(alvo) > 0 else (False, "O PDF saiu vazio.")


def _autoteste():
    import tempfile
    with tempfile.TemporaryDirectory() as pasta:
        txt = os.path.join(pasta, "nota.txt")
        open(txt, "w", encoding="utf-8").write("Ola shelf\nsegunda linha")
        ok, pdf = converter(txt, "pdf")
        assert ok and open(pdf, "rb").read(4) == b"%PDF", pdf
        ok, z = converter(txt, "zip")
        assert ok and zipfile.ZipFile(z).namelist() == ["nota.txt"]
        ok, erro = converter(txt, "png")
        assert not ok
    print("autoteste shelf OK")


if __name__ == "__main__":
    import sys
    if "--autoteste" in sys.argv:
        _autoteste()
