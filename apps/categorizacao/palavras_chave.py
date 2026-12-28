"""Palavras de cada categoria, sem acentos e em minúsculas.

Escritas a partir dos nomes das categorias e das contas de janeiro a agosto. As contas de
setembro a dezembro são de teste e não devem ser usadas para mudar esta lista.
O asterisco aceita qualquer final: "contab*" vale para contábil e contabilidade.
"""

PALAVRAS = {
    "3.01": ("aluguel", "condomin*", "imovel", "imoveis", "galpao"),
    "3.02": ("energia", "luz", "eletric*", "kwh"),
    "3.03": ("agua", "esgot*", "saneamento", "hidrometro"),
    "3.04": ("internet", "banda larga", "fibra", "telefon*", "linhas moveis", "ramais"),
    "3.05": ("papelaria", "resma*", "caneta*", "toner", "expediente", "envelope*"),
    "3.06": ("limpeza", "faxina", "higiene", "detergente", "desinfetante", "sabonete"),
    "3.07": ("manut*", "conserto*", "reparo*", "pintura", "troca de"),
    "3.08": ("software", "licenca*", "assinatura*", "saas", "antivirus", "nuvem"),
    "3.09": ("informatica", "notebook*", "monitor", "impressora", "roteador", "ssd"),
    "3.10": ("contab*", "juridic*", "advoca*", "advogad*", "honorarios", "tributaria"),
    "3.11": ("frete", "entregas", "transporte*", "motoboy", "encomenda*"),
    "3.12": ("publicidade", "marketing", "campanha", "anuncio*", "banner*", "folder*"),
    "3.13": ("viage*", "hospedagem", "hotel", "passage*", "diaria*"),
    "3.14": ("treinamento", "curso*", "capacitacao", "workshop", "aulas"),
    "3.15": ("seguro*", "apolice", "seguradora"),
}
