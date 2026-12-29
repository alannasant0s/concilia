# Concilia

[![Testes](https://github.com/alannasant0s/concilia/actions/workflows/testes.yml/badge.svg)](https://github.com/alannasant0s/concilia/actions/workflows/testes.yml)

Confere se os boletos pagos pelo banco correspondem às contas a pagar e separa para revisão o que não bate. Lê boletos em PDF e o retorno bancário CNAB 240, concilia por regras e usa IA só para sugerir a categoria contábil.

Python 3.12, Django 5.2, PostgreSQL 17, Docker, Tesseract, Gemini/Claude, pytest e GitHub Actions.

## Contexto

Trabalho com conciliação de pagamentos no dia a dia, e este projeto replica uma operação que eu criei. O código foi escrito do zero para o portfólio e todos os dados são fictícios. Não há código, documento ou dado da operação original neste repositório.

Pagamento rejeitado, valor divergente, boleto duplicado, pagamento sem conta e conta sem pagamento vão para revisão com o motivo registrado.

## O sistema

![Painel com 412 casos conciliados, 26 pendentes e 72 divergências, e as filas que precisam de uma pessoa](docs/imagens/painel.png)

Cada sugestão da IA abaixo do limite de confiança entra em uma fila, com o motivo:

![Fila de categorias para revisar, com a sugestão, a confiança e o motivo de cada conta](docs/imagens/fila-de-categorias.png)

Quem revisa vê a explicação do modelo e o histórico, e a decisão registrada passa a valer:

![Revisão da categoria de uma conta com descrição vaga, com a sugestão do Gemini e o histórico de decisões](docs/imagens/revisao-de-categoria.png)

## Resultados

A base tem 500 contas, 75 delas com um problema inserido de propósito, e mais 10 pagamentos sem conta correspondente, num total de 510 casos. A comparação é feita com um gabarito que a aplicação não acessa.

| Medida | Resultado |
|---|---|
| Boletos com texto no PDF, lidos | 484 de 484 |
| Boletos escaneados, lidos por OCR | 15 de 16 |
| Boletos aceitos com dado errado | 0 |
| Situações iguais ao gabarito | 509 de 510 |
| Pagamentos conciliados indevidamente | 0 |

O boleto não lido e a situação diferente são o mesmo caso: o OCR trocou um dígito do CNPJ, a validação barrou e ele foi para revisão.

A base é sintética e foi gerada para exercitar essas regras. O resultado mostra que as regras foram bem implementadas, não como se sairiam com dados reais.

### Categorização

Prompt e limite de confiança foram ajustados com as contas de janeiro a agosto e congelados em um commit. Só depois as 164 contas de setembro a dezembro foram enviadas ao modelo, uma única vez.

| Setembro a dezembro, 164 contas | Palavras-chave | Consulta ao histórico | Gemini 3.5 Flash-Lite |
|---|---|---|---|
| Sugestões certas | 133 (81,1%) | 160 (97,6%) | 161 (98,2%) |
| Enviadas para revisão | 53 (32,3%) | 5 (3,0%) | 16 (9,8%) |
| Categorias erradas aprovadas | 0 | 3 | 0 |
| Custo por 100 contas | 0 | 0 | US$ 0,025 |

A consulta ao histórico não faz parte do sistema. Ela repete a categoria que a mesma frase teve entre janeiro e agosto, e serve para saber se o modelo ganha de uma solução simples. **Em acertos, não ganha:** é praticamente um empate. A diferença está nas descrições vagas. A consulta aprovou 3 categorias erradas porque a frase tinha aparecido uma única vez, e o modelo mandou as três para revisão. Exigir mais exemplos por frase talvez resolvesse isso sem IA, mas a regra não foi ajustada depois de ver o resultado.

O modelo dispensa o histórico classificado, o que ajuda no começo. Com histórico e frases que se repetem, a consulta deveria vir primeiro, e o modelo ficaria com o que é novo.

Os 3 erros do Gemini são de descrições sem informação suficiente, como "NF 2652", e os três foram para revisão. O limite de confiança de 0,95 tem um preço: as outras 13 contas em revisão estavam certas.

O teste é mais fácil do que um caso real. Os 40 fornecedores aparecem nos dois períodos, e 159 das 164 descrições seguem modelos de frase que já existiam entre janeiro e agosto.

O relatório completo, com tempo, custo e volume de revisão, está em [docs/avaliacao.md](docs/avaliacao.md).

## Arquitetura

![Arquitetura do Concilia: boletos, retorno do banco e contas a pagar são validados, a conciliação é feita por regras, a IA só sugere a categoria e as dúvidas vão para revisão humana](docs/arquitetura.svg)

## Como rodar

Requisitos: Git e Docker.

```bash
git clone https://github.com/alannasant0s/concilia.git
cd concilia
cp .env.example .env
```

Defina uma `DJANGO_SECRET_KEY` longa e aleatória no `.env` e suba a aplicação:

```bash
docker compose up --build -d
```

Gere a base fictícia e execute o fluxo. A leitura dos 500 boletos leva de 1 a 3 minutos.

```bash
docker compose exec web python -m gerador
docker compose exec web python manage.py importar_csvs dados
docker compose exec web python manage.py ler_boletos dados/boletos
docker compose exec web python manage.py importar_retornos dados/retorno
docker compose exec web python manage.py conciliar
docker compose exec web python manage.py categorizar --todas
docker compose exec web python manage.py createsuperuser
```

A aplicação fica em http://localhost:8000. A página inicial mostra o painel com conciliados, pendentes e divergências.

Para comparar o resultado com o gabarito e gerar o relatório:

```bash
docker compose exec web python -m avaliacao --saida dados/avaliacao.md
```

Com a configuração padrão, o relatório traz só as palavras-chave. O publicado em [docs/avaliacao.md](docs/avaliacao.md) inclui o Gemini.

### Testes

Depois de criar o `.env`, um comando constrói a imagem, sobe o banco e roda tudo:

```bash
docker compose run --rm --build web pytest
```

Com a imagem pronta, os testes não usam a internet nem chaves de API.

### Categorização com Gemini

A configuração padrão usa palavras-chave e não depende de API. Para usar o Gemini, crie uma chave no [Google AI Studio](https://aistudio.google.com/apikey) e altere o `.env`:

```text
CATEGORIZADOR=gemini
GEMINI_API_KEY=sua_chave
```

```bash
docker compose up -d --force-recreate web
docker compose exec web python manage.py categorizar --quantidade 10
```

Se a cota acabar, o comando é interrompido e a próxima execução processa só as contas pendentes.

## Decisões técnicas

- **Conciliação por regras.** O resultado precisa ser sempre o mesmo e explicável em uma auditoria. A IA só sugere a categoria contábil, que depende de interpretar descrições livres.
- **O OCR não é aceito sozinho.** A leitura passa por três conferências: dígitos verificadores, dados impressos e dados da conta. Em um teste com 40 boletos degradados, a terceira barrou 4 erros que tinham passado pelas outras.
- **Importar duas vezes não duplica.** O hash reconhece o arquivo repetido, e restrições do PostgreSQL protegem mesmo se a aplicação falhar.
- **Uma conciliação por vez.** Duas execuções simultâneas podiam gravar um resultado antigo por cima do novo. Uma trava do PostgreSQL impede isso, e os testes reproduzem o caso.

Os motivos, o que foi medido e as falhas encontradas estão em [docs/decisoes.md](docs/decisoes.md).

## Limitações

- O Docker Compose é para uso local: roda o servidor de desenvolvimento do Django, com debug ativo.
- O leitor segue o layout do Banco do Brasil, complementado pelo padrão FEBRABAN. Outros bancos exigem revisão das posições e dos códigos de ocorrência.
- Só trata pagamento de boleto. Contas de consumo, com linha digitável de 48 dígitos, estão fora do escopo.
- Não se conecta a bancos, não gera remessa e não executa pagamentos.
- Os CNPJs fictícios têm dígito verificador inválido de propósito, para não coincidirem com os de empresas reais. O sistema valida só o formato.
- No plano gratuito do Gemini, o Google pode usar os dados enviados para melhorar seus produtos. Com dados reais, seria necessário um plano pago ou um modelo local.

## Licença

[MIT](LICENSE).
