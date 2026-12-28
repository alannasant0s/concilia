"""Categorias, fornecedores inventados e descrições das contas.

As descrições misturam sinônimos, abreviações e termos que servem a mais de uma categoria.
Foram escritas antes das regras por palavra-chave, para não favorecer essa versão na avaliação.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Categoria:
    nome: str
    valor_minimo: int  # em reais
    valor_maximo: int
    descricoes: tuple[str, ...]


CATEGORIAS = {
    "3.01": Categoria(
        "Aluguel e condomínio",
        1800,
        9500,
        (
            "Aluguel da sala comercial, {mes}",
            "Locação do galpão ref. {mes}",
            "Taxa condominial {mes}",
            "Cota de condomínio + fundo de reserva",
            "Loc. imóvel bloco B - {mes}",
            "Mensalidade do espaço ocupado no centro",
        ),
    ),
    "3.02": Categoria(
        "Energia elétrica",
        350,
        4200,
        (
            "Consumo de energia {mes}",
            "Fatura de luz do escritório",
            "Fornecimento elétrico, medidor {num}",
            "Cons. kWh ref. {mes}",
            "Demanda contratada + consumo, un. {num}",
            "Conta de luz do galpão",
        ),
    ),
    "3.03": Categoria(
        "Água e esgoto",
        120,
        1100,
        (
            "Fatura de água {mes}",
            "Abastecimento e esgotamento sanitário",
            "Consumo m³ ref. {mes}",
            "Água/esgoto hidrômetro {num}",
            "Saneamento da unidade 2",
        ),
    ),
    "3.04": Categoria(
        "Telefonia e internet",
        90,
        1900,
        (
            "Link dedicado 300 mega, {mes}",
            "Plano de voz e dados corporativo",
            "Banda larga da filial",
            "Linhas móveis da equipe ref. {mes}",
            "Mens. fibra óptica contrato {num}",
            "Pacote de ramais em nuvem",
        ),
    ),
    "3.05": Categoria(
        "Material de escritório",
        60,
        1600,
        (
            "Resmas A4 e canetas",
            "Reposição de papelaria, pedido {num}",
            "Mat. expediente {mes}",
            "Pastas, grampos e envelopes",
            "Cartuchos e toner para impressora",
            "Agendas e blocos para a equipe",
        ),
    ),
    "3.06": Categoria(
        "Limpeza e higiene",
        80,
        2800,
        (
            "Detergente, desinfetante e sacos de lixo",
            "Serviço de faxina quinzenal",
            "Papel toalha e sabonete líquido",
            "Equipe de conservação predial {mes}",
            "Mat. de higiene, pedido {num}",
            "Lavagem de vidros e carpetes",
        ),
    ),
    "3.07": Categoria(
        "Manutenção e reparos",
        150,
        5200,
        (
            "Conserto do ar-condicionado",
            "Troca de fiação elétrica da recepção",
            "Reparo hidráulico no banheiro",
            "Manut. preventiva do elevador {mes}",
            "Pintura e correção de infiltração",
            "Visita técnica OS {num}, troca de peças",
        ),
    ),
    "3.08": Categoria(
        "Software e assinaturas",
        70,
        3600,
        (
            "Licenças do sistema de gestão {mes}",
            "Assinatura mensal da plataforma de projetos",
            "Renovação de antivírus, 25 usuários",
            "Hospedagem em nuvem {mes}",
            "Mens. SaaS contrato {num}",
            "Upgrade de plano do CRM",
        ),
    ),
    "3.09": Categoria(
        "Equipamentos de informática",
        220,
        9800,
        (
            "2 notebooks para o comercial",
            "Monitor 27 pol. e teclado sem fio",
            "Roteador e switch 24 portas",
            "SSD e memória para estações",
            "Impressora multifuncional, pedido {num}",
            "Nobreak para o rack",
        ),
    ),
    "3.10": Categoria(
        "Serviços contábeis e jurídicos",
        450,
        6800,
        (
            "Honorários contábeis {mes}",
            "Assessoria jurídica, processo {num}",
            "Fechamento de balancete e folha",
            "Consultoria tributária",
            "Elaboração de contrato social",
            "Hon. advocatícios ref. {mes}",
        ),
    ),
    "3.11": Categoria(
        "Frete e entregas",
        45,
        2400,
        (
            "Transporte de mercadoria CT {num}",
            "Coletas e entregas de {mes}",
            "Motoboy, 14 viagens",
            "Envio de encomendas para clientes",
            "Carreto de móveis para a filial",
            "Frete rodoviário, 3 volumes",
        ),
    ),
    "3.12": Categoria(
        "Publicidade e marketing",
        200,
        7500,
        (
            "Campanha em redes sociais {mes}",
            "Impressão de folders e banners",
            "Anúncios patrocinados ref. {mes}",
            "Criação de identidade visual",
            "Estande na feira do setor",
            "Produção de vídeo institucional",
        ),
    ),
    "3.13": Categoria(
        "Viagens e hospedagem",
        180,
        5400,
        (
            "Passagens aéreas equipe comercial",
            "Diárias de hotel, 3 noites",
            "Reserva de hospedagem {num}",
            "Locação de veículo para visita a cliente",
            "Translado e pernoite, evento de {mes}",
        ),
    ),
    "3.14": Categoria(
        "Treinamento",
        150,
        4600,
        (
            "Curso de planilhas para 8 pessoas",
            "Capacitação em atendimento, turma {num}",
            "Workshop de liderança",
            "Inscrição em congresso",
            "Aulas de inglês {mes}",
            "Reciclagem de brigada de incêndio",
        ),
    ),
    "3.15": Categoria(
        "Seguros",
        200,
        3900,
        (
            "Apólice empresarial {num}, parcela",
            "Prêmio do seguro patrimonial",
            "Seguro da frota ref. {mes}",
            "Cobertura de incêndio e roubo",
            "Endosso da apólice {num}",
        ),
    ),
}

DESCRICOES_VAGAS = (
    "Serviços prestados",
    "Conforme combinado",
    "Ref. pedido {num}",
    "Diversos",
    "NF {num}",
    "Parcela 2/3",
    "Cobrança mensal",
    "Valor em aberto",
    "Ajuste",
    "Conf. contrato {num}",
    "Itens solicitados",
    "Mensalidade {mes}",
)

# (nome inventado, categorias que o fornecedor atende)
FORNECEDORES = (
    ("Zumbrelix Imóveis", ("3.01",)),
    ("Condomínio Torre Quixanda", ("3.01",)),
    ("Vorlândia Locações", ("3.01", "3.13")),
    ("Luzânfera Energia", ("3.02",)),
    ("Eletrovex do Planalto Azul", ("3.02",)),
    ("Aquamirtes Saneamento", ("3.03",)),
    ("Hidrofábula Serviços", ("3.03", "3.07")),
    ("Telefúnia Comunicações", ("3.04",)),
    ("Fibranjo Internet", ("3.04",)),
    ("Conectróvia Tecnologia", ("3.04", "3.08", "3.09")),
    ("Papirônimo Papelaria", ("3.05",)),
    ("Rabiscolândia Comercial", ("3.05",)),
    ("Atacadim Brumélio", ("3.05", "3.06", "3.09")),
    ("Distribuidora Trambolhix", ("3.05", "3.06")),
    ("Limpíssima Fazdeconta", ("3.06",)),
    ("Brilhúria Conservação", ("3.06", "3.07")),
    ("Consertópolis Reparos", ("3.07",)),
    ("Parafúzio Engenharia", ("3.07",)),
    ("Multisserv Gorbalino", ("3.06", "3.07", "3.11")),
    ("Nuvelópis Sistemas", ("3.08",)),
    ("Softgúmia Assinaturas", ("3.08",)),
    ("Bytanga Soluções", ("3.08", "3.09", "3.14")),
    ("Chipolândia Informática", ("3.09",)),
    ("Tecnotrufa Equipamentos", ("3.09", "3.07")),
    ("Balancete Quimérico Contábil", ("3.10",)),
    ("Advocacia Pindaropa", ("3.10",)),
    ("Consultoria Miragélica", ("3.10", "3.14")),
    ("Entregópolis Transportes", ("3.11",)),
    ("Motofábula Entregas", ("3.11",)),
    ("Transzíngaro Cargas", ("3.11",)),
    ("Propagândula Mídia", ("3.12",)),
    ("Agência Farolúcio", ("3.12",)),
    ("Gráfica Tintúmbia", ("3.12", "3.05")),
    ("Eventúrio Produções", ("3.12", "3.13", "3.14")),
    ("Viajúpiter Turismo", ("3.13",)),
    ("Hotel Sonhandira", ("3.13",)),
    ("Escola Sabichônia", ("3.14",)),
    ("Instituto Aprendélio", ("3.14",)),
    ("Seguradora Amparúnia", ("3.15",)),
    ("Corretora Guardibelo", ("3.15",)),
)
