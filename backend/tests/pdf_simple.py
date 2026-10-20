"""PDF mínimos con texto, generados en la prueba (sin dependencias ni red).

Una página por elemento de ``paginas``; cada línea con Helvetica (WinAnsi, así que admite
tildes y ñ). pypdf extrae el texto como de un PDF real.
"""
from __future__ import annotations


def _escapar(line: str) -> bytes:
    raw = line.encode("cp1252", "replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def pdf_con_texto(paginas: list[list[str]]) -> bytes:
    objs: list[bytes] = []
    n_pages = len(paginas)
    # 1 catálogo, 2 páginas, 3 fuente, luego (página, contenido) por cada página.
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(n_pages))
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>".encode())
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    for i, lines in enumerate(paginas):
        stream = b"BT /F1 11 Tf 14 TL 50 790 Td " + b" ".join(b"(" + _escapar(l) + b") '" for l in lines) + b" ET"
        objs.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> "
            f"/Contents {5 + 2 * i} 0 R >>".encode()
        )
        objs.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for n, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def pdf_cifrado(paginas: list[list[str]], clave: str = "secreta") -> bytes:
    """El mismo PDF protegido con contraseña (RC4, sin dependencias extra)."""
    import io

    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(pdf_con_texto(paginas))))
    writer.encrypt(user_password=clave, owner_password=clave, algorithm="RC4-128")
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()
