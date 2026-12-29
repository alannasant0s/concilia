# Avaliação

Gerado por `python -m avaliacao`, que compara o que o sistema fez sozinho com o gabarito. Os dados são sintéticos e foram criados para este projeto, então os números não preveem o resultado em uma empresa real.

## Erros sem aviso

Casos errados que o sistema tratou como certos. É a medida mais importante.

| Medida | Casos |
| --- | --- |
| Boletos aceitos com dado errado | 0 |
| Casos conciliados indevidamente | 0 |
| Categorias erradas aprovadas, Palavras-chave (teste) | 0 |
| Categorias erradas aprovadas, gemini-3.5-flash-lite (teste) | 0 |

## Leitura dos boletos

Certo: linha digitável, valor, vencimento e número do documento corretos.

| Boletos | Lidos certos | Em revisão | Erros sem aviso |
| --- | --- | --- | --- |
| Com texto no PDF | 484 de 484 (100,0%) | 0 | 0 |
| Escaneados (OCR) | 15 de 16 (93,8%) | 1 | 0 |

## Conciliação

Iguais ao gabarito: 509 de 510 (99,8%).

| Situação correta | Acertos |
| --- | --- |
| Conciliado | 412 de 413 (99,8%) |
| Divergência de valor | 20 de 20 (100,0%) |
| Em aberto | 25 de 25 (100,0%) |
| Rejeitado | 12 de 12 (100,0%) |
| Sem correspondência | 10 de 10 (100,0%) |
| Suspeita de duplicidade | 30 de 30 (100,0%) |

Diferentes do gabarito:

| Caso | Correto | Sistema |
| --- | --- | --- |
| conta 264 | Conciliado | Em revisão |

## Categorias

Os ajustes usaram só janeiro a agosto. Setembro a dezembro mostra o resultado em contas que não serviram para ajustar o prompt nem o limite. Os fornecedores e os modelos de frase se repetem nos dois períodos, então o teste é mais fácil do que um caso real.

### Teste: setembro a dezembro

| Versão | Sugestão certa | Para revisão | Erros sem aviso | Descrições vagas revisadas | Sem resposta |
| --- | --- | --- | --- | --- | --- |
| Palavras-chave | 133 de 164 (81,1%) | 53 de 164 (32,3%) | 0 | 4 de 4 (100,0%) | 0 |
| gemini-3.5-flash-lite | 161 de 164 (98,2%) | 16 de 164 (9,8%) | 0 | 4 de 4 (100,0%) | 0 |
| Consulta ao histórico | 160 de 164 (97,6%) | 5 de 164 (3,0%) | 3 | 1 de 4 (25,0%) | 0 |

A consulta ao histórico não faz parte do sistema. É uma comparação: repete a categoria que a mesma frase teve entre janeiro e agosto, sem contar mês e números, e usa a do fornecedor quando a frase é nova. Só aprova frase que sempre teve a mesma categoria. Ela depende das 336 contas já classificadas, que o modelo não recebe.

Descrições do teste que repetem uma frase de janeiro a agosto: 159 de 164 (97,0%).

### Desenvolvimento: janeiro a agosto

| Versão | Sugestão certa | Para revisão | Erros sem aviso | Descrições vagas revisadas | Sem resposta |
| --- | --- | --- | --- | --- | --- |
| Palavras-chave | 260 de 336 (77,4%) | 115 de 336 (34,2%) | 0 | 8 de 8 (100,0%) | 0 |
| gemini-3.5-flash-lite | 326 de 336 (97,0%) | 30 de 336 (8,9%) | 0 | 8 de 8 (100,0%) | 0 |

### Escolha do limite: gemini-3.5-flash-lite

Só com janeiro a agosto. Limite em uso: 0,95.

| Limite | Erros sem aviso | Para revisão |
| --- | --- | --- |
| 0,80 | 5 | 9 |
| 0,90 | 2 | 12 |
| 0,95 | 0 | 30 |

## Trabalho que sobra para uma pessoa

| Revisão | Casos |
| --- | --- |
| Leitura do boleto | 1 |
| Conciliação, contas | 88 |
| Conciliação, pagamentos sem conta | 10 |
| Categoria, com Palavras-chave | 168 |
| Contas com alguma revisão, com Palavras-chave | 227 de 500 (45,4%) |
| Categoria, com gemini-3.5-flash-lite | 46 |
| Contas com alguma revisão, com gemini-3.5-flash-lite | 130 de 500 (26,0%) |

## Custo e tempo

| Parte | Tempo (mediana) | Custo por 100 boletos |
| --- | --- | --- |
| Leitura, com texto no pdf | 0,1 s por boleto | 0 |
| Leitura, escaneados (ocr) | 6,2 s por boleto | 0 |
| Categoria, Palavras-chave | não medido | 0 |
| Categoria, gemini-3.5-flash-lite | 1,2 s por conta (164 medidas) | US$ 0,025 |

O custo usa o preço do plano pago em dezembro de 2026. No plano gratuito do Gemini não há cobrança, mas o sistema espera entre os pedidos, e essa espera não entra no tempo acima.
