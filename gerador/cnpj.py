"""CNPJ fictício, com dígito verificador incorreto de propósito."""

from random import Random

PESOS = (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)


def digitos_cnpj(raiz: str) -> str:
    """Calcula os dois dígitos corretos para as 12 primeiras posições."""
    completo = raiz
    for _ in range(2):
        pesos = PESOS[-len(completo) :]
        resto = sum(int(d) * p for d, p in zip(completo, pesos, strict=True)) % 11
        completo += str(0 if resto < 2 else 11 - resto)
    return completo[12:]


def cnpj_ficticio(sorteio: Random) -> str:
    raiz = f"{sorteio.randint(10_000_000, 99_999_999)}0001"
    errado = (int(digitos_cnpj(raiz)) + sorteio.randint(1, 99)) % 100
    return f"{raiz}{errado:02d}"


def formatar_cnpj(cnpj: str) -> str:
    return f"{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}"
