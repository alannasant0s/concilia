# Decisões técnicas

Anotações para o README da Etapa 7.

## Posições do CNAB conferidas em duas fontes

O layout segue o manual do Banco do Brasil (novembro/2019) e foi comparado com o padrão FEBRABAN 10.11. No cabeçalho do arquivo, o manual do BB informa 19 dígitos para o campo das posições 172 a 191, mas elas somam 20, como está no da FEBRABAN.

Em um arquivo de posição fixa, um caractere a menos desloca todos os campos seguintes. Por isso:

- um teste confere se cada registro cobre as posições 1 a 240, sem buracos nem sobreposição;
- outros testes usam posições transcritas do manual, separadas das que o código usa.

## Semente fixa

Os dados fictícios partem sempre da mesma semente. Assim, uma mudança no resultado da avaliação vem do código, não dos dados, e qualquer pessoa pode recriar os arquivos e conferir os números.

## Importação sem duplicar

Há duas barreiras. O hash do arquivo reconhece um arquivo já importado. As restrições de unicidade no PostgreSQL impedem a repetição mesmo que o código Python falhe.

O arquivo entra inteiro ou não entra. Se uma conta já importada volta com dados diferentes, o arquivo é recusado e a diferença aparece na mensagem, sem sobrescrever o que estava no banco.
