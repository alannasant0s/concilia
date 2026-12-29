"""Monta o relatório em Markdown. O mesmo banco gera sempre o mesmo texto."""

from decimal import Decimal
from statistics import median

from apps.conciliacao.models import Conciliacao
from avaliacao import coleta
from avaliacao.consulta import Exemplo, consultar, frase
from avaliacao.gabarito import Caso
from avaliacao.medidas import (
    com_limite,
    medir_categorias,
    medir_conciliacao,
    medir_leitura,
    separar_periodos,
)

# Dólares por milhão de tokens, de entrada e de saída, consultados em dezembro de 2026.
PRECOS = {
    "gemini-3.5-flash-lite": (Decimal("0.30"), Decimal("2.50")),
    "claude-haiku-5-5": (Decimal("0.10"), Decimal("0.50")),
}
LIMITES = (Decimal("0.80"), Decimal("0.90"), Decimal("0.95"))
METODOS = {"texto": "Com texto no PDF", "ocr": "Escaneados (OCR)", "nenhum": "Ilegíveis"}
SITUACOES = dict(Conciliacao.Situacao.choices)


def _numero(valor, casas: int = 0) -> str:
    return f"{valor:.{casas}f}".replace(".", ",")


def _parte(quantidade: int, total: int) -> str:
    if not total:
        return "sem casos"
    return f"{quantidade} de {total} ({_numero(100 * quantidade / total, 1)}%)"


def _tabela(cabecalho: list[str], linhas: list[list]) -> list[str]:
    todas = [cabecalho, ["---"] * len(cabecalho), *linhas]
    return ["| " + " | ".join(str(c).replace("|", "/") for c in linha) + " |" for linha in todas]


def _situacao(chave: str) -> str:
    return " e ".join(SITUACOES.get(parte, parte) for parte in chave.split(" e "))


def _leitura(medidas) -> list[str]:
    linhas = [
        [
            METODOS.get(metodo, metodo.capitalize()),
            _parte(m.certos, m.total),
            m.em_revisao,
            len(m.erros_sem_aviso),
        ]
        for metodo, m in sorted(medidas.items(), reverse=True)
    ]
    texto = ["## Leitura dos boletos", ""]
    texto += ["Certo: linha digitável, valor, vencimento e número do documento corretos.", ""]
    return texto + _tabela(["Boletos", "Lidos certos", "Em revisão", "Erros sem aviso"], linhas)


def _conciliacao(medida) -> list[str]:
    linhas = [
        [_situacao(situacao), _parte(certos, total)]
        for situacao, (certos, total) in sorted(medida.por_situacao.items())
    ]
    texto = [
        "## Conciliação",
        "",
        f"Iguais ao gabarito: {_parte(medida.certos, medida.total)}.",
        "",
    ]
    texto += _tabela(["Situação correta", "Acertos"], linhas)
    if medida.diferentes:
        diferentes = [[n, _situacao(e), _situacao(o)] for n, e, o in medida.diferentes]
        texto += ["", "Diferentes do gabarito:", ""]
        texto += _tabela(["Caso", "Correto", "Sistema"], diferentes)
    return texto


def _linha_da_versao(nome: str, medida) -> list:
    return [
        nome,
        _parte(medida.certas, medida.respondidas),
        _parte(medida.em_revisao, medida.respondidas),
        len(medida.erros_sem_aviso),
        _parte(medida.vagas_em_revisao, medida.vagas),
        medida.total - medida.respondidas,
    ]


def _nome(versao) -> str:
    return "Palavras-chave" if versao.origem == "palavras_chave" else versao.nome


def _consulta(desenvolvimento, teste, descricoes) -> tuple[dict, list[str]]:
    """O que uma tabela com as decisões de janeiro a agosto responderia no teste."""
    historico = [Exemplo(*descricoes[caso.conta], caso.categoria) for caso in desenvolvimento]
    decisoes = {caso.conta: consultar(historico, *descricoes[caso.conta]) for caso in teste}
    conhecidas = {frase(exemplo.descricao) for exemplo in historico}
    repetidas = sum(frase(descricoes[caso.conta][1]) in conhecidas for caso in teste)
    return decisoes, [
        "",
        "A consulta ao histórico não faz parte do sistema. É uma comparação: repete a categoria "
        "que a mesma frase teve entre janeiro e agosto, sem contar mês e números, e usa a do "
        "fornecedor quando a frase é nova. Só aprova frase que sempre teve a mesma categoria. Ela "
        f"depende das {len(historico)} contas já classificadas, que o modelo não recebe.",
        "",
        f"Descrições do teste que repetem uma frase de janeiro a agosto: "
        f"{_parte(repetidas, len(teste))}.",
    ]


def _categorias(versoes, desenvolvimento, teste) -> list[str]:
    cabecalho = [
        "Versão",
        "Sugestão certa",
        "Para revisão",
        "Erros sem aviso",
        "Descrições vagas revisadas",
        "Sem resposta",
    ]
    texto = ["## Categorias", ""]
    if not versoes:
        return [*texto, "Nenhuma sugestão registrada. Rode o comando `categorizar --todas`."]
    texto += [
        "Os ajustes usaram só janeiro a agosto. Setembro a dezembro mostra o resultado em contas "
        "que não serviram para ajustar o prompt nem o limite. Os fornecedores e os modelos de "
        "frase se repetem nos dois períodos, então o teste é mais fácil do que um caso real.",
    ]
    descricoes = coleta.descricoes()
    for titulo, casos in (
        ("Teste: setembro a dezembro", teste),
        ("Desenvolvimento: janeiro a agosto", desenvolvimento),
    ):
        linhas = [_linha_da_versao(_nome(v), medir_categorias(casos, v.decisoes)) for v in versoes]
        explicacao = []
        if casos is teste and teste and desenvolvimento:
            decisoes, explicacao = _consulta(desenvolvimento, teste, descricoes)
            medida = medir_categorias(teste, decisoes)
            linhas.append(_linha_da_versao("Consulta ao histórico", medida))
        texto += ["", f"### {titulo}", "", *_tabela(cabecalho, linhas), *explicacao]

    corretas = {caso.conta: caso.categoria for caso in teste + desenvolvimento}
    erros = [
        [_nome(v), periodo, conta, *descricoes[conta], v.decisoes[conta].categoria, corretas[conta]]
        for v in versoes
        for periodo, casos in (("teste", teste), ("desenvolvimento", desenvolvimento))
        for conta in medir_categorias(casos, v.decisoes).erros_sem_aviso
    ]
    if erros:
        colunas = ["Versão", "Período", "Conta", "Fornecedor", "Descrição", "Sugerida", "Correta"]
        texto += ["", "### Categorias erradas aprovadas sem aviso", "", *_tabela(colunas, erros)]

    for versao in versoes:
        if versao.origem != "modelo":
            continue
        linhas = []
        for limite in LIMITES:
            medida = medir_categorias(desenvolvimento, com_limite(versao.decisoes, limite))
            linhas.append([_numero(limite, 2), len(medida.erros_sem_aviso), medida.em_revisao])
        texto += ["", f"### Escolha do limite: {versao.nome}", ""]
        texto += [f"Só com janeiro a agosto. Limite em uso: {_numero(versao.limite, 2)}.", ""]
        texto += _tabela(["Limite", "Erros sem aviso", "Para revisão"], linhas)
    return texto


def _trabalho(leituras, obtidas, versoes, total: int) -> list[str]:
    boletos = [m for m in leituras.values() if not m.lido]
    contas = {c for c, s in obtidas.items() if isinstance(c, int) and s != ["conciliado"]}
    extras = [c for c in obtidas if isinstance(c, str)]
    linhas = [
        ["Leitura do boleto", len(boletos)],
        ["Conciliação, contas", len(contas)],
        ["Conciliação, pagamentos sem conta", len(extras)],
    ]
    for versao in versoes:
        pendentes = {c for c, d in versao.decisoes.items() if not d.aprovada}
        linhas.append([f"Categoria, com {_nome(versao)}", len(pendentes)])
        ao_menos_uma = _parte(len(contas | pendentes), total)
        linhas.append([f"Contas com alguma revisão, com {_nome(versao)}", ao_menos_uma])
    return ["## Trabalho que sobra para uma pessoa", "", *_tabela(["Revisão", "Casos"], linhas)]


def _custo(versoes) -> list[str]:
    tempos = coleta.segundos_por_boleto()
    linhas = [
        [
            f"Leitura, {METODOS.get(metodo, metodo).lower()}",
            f"{_numero(segundos, 1)} s por boleto",
            "0",
        ]
        for metodo, segundos in sorted(tempos.items(), reverse=True)
    ]
    for versao in versoes:
        tempo = "não medido"
        if versao.duracoes_ms:
            segundos = median(versao.duracoes_ms) / 1000
            tempo = f"{_numero(segundos, 1)} s por conta ({len(versao.duracoes_ms)} medidas)"
        custo = "0" if versao.origem == "palavras_chave" else "preço não cadastrado"
        if versao.nome in PRECOS and versao.chamadas:
            entrada, saida = PRECOS[versao.nome]
            total = (versao.tokens_entrada * entrada + versao.tokens_saida * saida) / 1_000_000
            custo = f"US$ {_numero(100 * total / versao.chamadas, 3)}"
        linhas.append([f"Categoria, {_nome(versao)}", tempo, custo])
    return [
        "## Custo e tempo",
        "",
        *_tabela(["Parte", "Tempo (mediana)", "Custo por 100 boletos"], linhas),
        "",
        "O custo usa o preço do plano pago em dezembro de 2026. No plano gratuito do Gemini não há "
        "cobrança, mas o sistema espera entre os pedidos, e essa espera não entra no tempo acima.",
    ]


def montar(casos: list[Caso]) -> str:
    leituras = coleta.leituras()
    obtidas = coleta.conciliacoes()
    versoes = coleta.versoes()
    desenvolvimento, teste = separar_periodos(casos, coleta.vencimentos())
    leitura = medir_leitura(casos, leituras)
    conciliacao = medir_conciliacao(casos, obtidas)

    sem_aviso = [
        ["Boletos aceitos com dado errado", sum(len(m.erros_sem_aviso) for m in leitura.values())],
        ["Casos conciliados indevidamente", len(conciliacao.erros_sem_aviso)],
    ]
    for versao in versoes:
        erros = medir_categorias(teste, versao.decisoes).erros_sem_aviso
        sem_aviso.append([f"Categorias erradas aprovadas, {_nome(versao)} (teste)", len(erros)])

    partes = [
        [
            "# Avaliação",
            "",
            "Gerado por `python -m avaliacao`, que compara o que o sistema fez sozinho com o "
            "gabarito. Os dados são sintéticos e foram criados para este projeto, então os números "
            "não preveem o resultado em uma empresa real.",
        ],
        [
            "## Erros sem aviso",
            "",
            "Casos errados que o sistema tratou como certos. É a medida mais importante.",
            "",
            *_tabela(["Medida", "Casos"], sem_aviso),
        ],
        _leitura(leitura),
        _conciliacao(conciliacao),
        _categorias(versoes, desenvolvimento, teste),
        _trabalho(leituras, obtidas, versoes, len(desenvolvimento) + len(teste)),
        _custo(versoes),
    ]
    if corrigidos := coleta.boletos_corrigidos():
        partes.append(
            [
                f"Atenção: {corrigidos} boleto(s) corrigido(s) por uma pessoa. A leitura conta "
                "como revisão, mas a conciliação já reflete a correção."
            ]
        )
    return "\n\n".join("\n".join(parte) for parte in partes) + "\n"
