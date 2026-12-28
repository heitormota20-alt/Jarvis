"""Conexao segura do Jarvis: confere os certificados pelo proprio Windows, como o navegador faz.

Sozinho, o Python so conhece os certificados que ja estao guardados no PC e e mais rigido que o Windows. Num PC novo (o
Windows so baixa o certificado quando precisa) ou com antivirus que inspeciona a internet, ele recusava sites certos
("CERTIFICATE_VERIFY_FAILED"). Com o truststore quem decide e o Windows. A conferencia continua ligada: site falso e recusado.

Importe este modulo antes de usar a rede. Sem o truststore (instalacao antiga), fica a conferencia normal do Python.
"""
import ssl

PELO_SISTEMA = False
try:
    import truststore
    truststore.inject_into_ssl()
    PELO_SISTEMA = True
except Exception as e:  # noqa: BLE001
    print("[rede] conferindo certificados pelo Python:", str(e)[:80])


def erro_certificado(e) -> bool:
    """O erro foi na conferencia do certificado (e nao falta de internet)?"""
    motivo = getattr(e, "reason", None)
    return (isinstance(e, ssl.SSLCertVerificationError) or isinstance(motivo, ssl.SSLCertVerificationError)
            or "CERTIFICATE_VERIFY_FAILED" in str(e))


def aviso_certificado(quem: str) -> str:
    return (f"O Windows não confirmou que a conexão com {quem} é segura. "
            "Confira a data e a hora do PC e tente de novo.")
