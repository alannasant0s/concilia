# Concilia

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

| Setembro a dezembro, 164 contas | Palavras-chave | Gemini 3.5 Flash-Lite |
|---|---|---|
| Sugestões certas | 133 (81,1%) | 161 (98,2%) |
| Enviadas para revisão | 53 (32,3%) | 16 (9,8%) |
| Categorias erradas aprovadas | 0 | 0 |
| Custo por 100 contas | 0 | US$ 0,025 |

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

### Conciliação por regras, IA só na categoria

A conciliação compara identificadores e valores. Precisa dar sempre o mesmo resultado e ser explicável em uma auditoria, por isso é feita por regras. O modelo de linguagem só sugere a categoria contábil, que depende de interpretar descrições livres como "Translado e pernoite, evento de jan/2026".

### Validação do OCR em três níveis

Os dígitos verificadores da linha digitável não cobrem o CNPJ nem o número do documento. A leitura só é aceita depois de conferir os dígitos, comparar valor e vencimento impressos com a linha digitável e comparar valor, vencimento e CNPJ com a conta. Em um teste com 40 boletos degradados, 4 passaram pelos dois primeiros níveis com um campo errado e foram barrados no terceiro.

### Importação idempotente

Reimportar o mesmo arquivo não duplica registros: o hash identifica o que já entrou, e restrições de unicidade no PostgreSQL garantem isso mesmo se a aplicação falhar. Se o mesmo pagamento vier em outro arquivo, a conciliação aponta suspeita de duplicidade. Cada arquivo entra inteiro ou é recusado. No retorno CNAB, quantidade ou soma incorreta no lote recusa o arquivo e informa a linha.

### Resultado independente da ordem dos arquivos

As regras avaliam todos os pagamentos em conjunto. Se um segundo pagamento da mesma conta chega depois, o primeiro também passa a ser suspeito, e a decisão anterior fica no histórico.

### Histórico de decisões

Na categorização, cada decisão registra origem, modelo, versão, confiança, data e, quando há revisão, quem decidiu. Na conciliação, registra a regra aplicada, os motivos, a diferença de valor e a data. A conclusão de quem revisou fica à parte e não altera o resultado da regra. Decisões substituídas continuam no banco, e o sistema não sobrescreve uma categoria definida por uma pessoa.

### Modelo de linguagem substituível

Palavras-chave, Gemini e Claude implementam a mesma interface e são escolhidos por configuração. A resposta é validada contra o plano de contas. Categoria inexistente, JSON inválido ou confiança abaixo do limite levam a conta para revisão. Se a API falha, a conta vai para revisão ou mantém a última sugestão válida. Os testes não acessam a rede.

### Execuções simultâneas

Duas conciliações ao mesmo tempo podiam gravar um resultado antigo por cima do novo. Uma trava do PostgreSQL, obtida antes da leitura, faz uma esperar a outra. Os testes reproduzem o caso com conexões separadas.

As demais decisões e as falhas encontradas estão em [docs/decisoes.md](docs/decisoes.md).

## Limitações

- O Docker Compose é para uso local: roda o servidor de desenvolvimento do Django, com debug ativo.
- O leitor segue o layout do Banco do Brasil, complementado pelo padrão FEBRABAN. Outros bancos exigem revisão das posições e dos códigos de ocorrência.
- Só trata pagamento de boleto. Contas de consumo, com linha digitável de 48 dígitos, estão fora do escopo.
- Não se conecta a bancos, não gera remessa e não executa pagamentos.
- Os CNPJs fictícios têm dígito verificador inválido de propósito, para não coincidirem com os de empresas reais. O sistema valida só o formato.
- No plano gratuito do Gemini, o Google pode usar os dados enviados para melhorar seus produtos. Com dados reais, seria necessário um plano pago ou um modelo local.

## Licença

[MIT](LICENSE).
