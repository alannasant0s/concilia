# Decisões técnicas

Motivos das principais escolhas do projeto e o que foi medido em cada uma.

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

## Leitura dos boletos: o OCR não é confiável sozinho

O sistema lê o texto do PDF e só usa o Tesseract quando a página é uma imagem. Nenhum dígito é adivinhado. Uma leitura só é aceita se passar por três conferências:

1. os dígitos verificadores da linha digitável;
2. o valor e o vencimento impressos, comparados com os da linha digitável;
3. o valor, o vencimento e o CNPJ, comparados com os da conta encontrada pelo "seu número".

Em um teste com 40 boletos estragados de propósito, 4 passaram pelas duas primeiras com um campo errado (o CNPJ ou o "seu número"). A terceira pegou os quatro. O teste também mostrou que o CNPJ do pagador podia ser confundido com o do beneficiário, o que foi corrigido.

Nos 500 boletos do projeto, 499 foram lidos e 1 foi para revisão, porque o OCR trocou um dígito do CNPJ. Nenhum foi aceito com erro.

## Conciliação

- **Rigor no lote, aviso no arquivo.** Quantidade ou soma errada no lote recusa o arquivo inteiro. Se só o total geral divergir, o arquivo entra com um aviso, porque os valores já foram conferidos no lote.
- **A ordem de chegada não importa.** As regras olham todos os pagamentos de uma vez. Um segundo pagamento torna suspeito também o primeiro.
- **O histórico é preservado.** Quando a situação muda, uma nova decisão é gravada e a anterior continua no banco.
- **Dúvida não concilia.** Boleto em revisão ou código inconclusivo do banco levam o pagamento para revisão.

Nos dados do projeto, 509 dos 510 casos bateram com o gabarito. O outro ficou em revisão, porque seu boleto não foi lido com segurança. Nenhum foi conciliado por engano. Os dados são sintéticos e feitos para essas regras, então esse resultado mostra que elas foram bem implementadas, não como se sairiam em uma empresa real.

## Falhas e casos de borda

**Duas conciliações ao mesmo tempo gravavam um resultado velho.** A execução A lia os pagamentos e demorava. Chegava um segundo pagamento da mesma conta, e a execução B marcava os dois como suspeita de duplicidade. A terminava depois e gravava "conciliado" por cima. A trava existente só agia depois da leitura. Agora uma trava do PostgreSQL (`pg_advisory_xact_lock`) vem antes dela, e uma execução espera a outra.

**Duas importações do mesmo arquivo ao mesmo tempo.** As restrições de unicidade já impediam a duplicação, mas a segunda execução terminava com erro. Agora ela responde que o arquivo já foi importado. Se forem dois boletos diferentes da mesma conta, o segundo vai para revisão.

**Pagamento com multa ou juros.** O banco paga um valor maior que o da conta. O sistema não desconta o acréscimo por conta própria: o caso vira divergência de valor, com a diferença registrada, e uma pessoa decide se a cobrança é devida. Se o pagamento atrasou mas o valor é igual, a conta concilia.

As corridas são reproduzidas em `tests/test_concorrencia.py`, com conexões separadas no PostgreSQL. O acréscimo e o desconto estão em `tests/test_conciliacao.py`.

## Categorização

- **Três versões, uma interface.** Palavras-chave, modelo de linguagem e simulada devolvem o mesmo JSON e passam pela mesma validação. A troca é feita no `.env`.
- **Gemini ou Claude.** Os dois usam o mesmo prompt e o mesmo formato. O projeto usa o plano gratuito do Gemini, no qual o Google pode usar os dados enviados para melhorar os produtos dele. Isso só é aceitável aqui porque os dados são fictícios; em uma empresa real, seria preciso um plano pago ou um modelo local.
- **Ritmo do plano gratuito.** O sistema espera entre os pedidos. Quando a cota acaba, o comando para na hora, e no dia seguinte continua de onde parou.
- **O sistema funciona sem a API.** Uma falha manda a conta para revisão e pode ser tentada de novo. Depois de três falhas seguidas, o comando para. Contas sem sugestão também aparecem na fila.
- **Nada é cobrado duas vezes.** Uma conta já respondida por um modelo e uma versão do prompt não é enviada de novo. Os tokens de cada chamada ficam registrados.
- **O texto da conta não é confiável.** Fornecedor e descrição vão como dados em JSON, e o formato da resposta só permite categorias que existem. Mesmo assim, a resposta é conferida ao chegar.
- **Duas decisões ao mesmo tempo não se sobrepõem.** O formulário leva a decisão que a pessoa viu. Se ela mudou, a tela pede uma nova conferência.
- **Limite de confiança por versão.** As palavras-chave usam 0,80 e os modelos, 0,95, porque cada versão segue uma escala própria. O limite do modelo foi escolhido com as 336 contas de janeiro a agosto, antes de enviar as de setembro a dezembro. Nelas, o Gemini acertou 326 categorias. Com 0,80, 5 erros seriam aprovados sem aviso e 9 contas iriam para revisão; com 0,90, seriam 2 e 12; com 0,95, nenhum e 30.
- **Mudar o limite não chama a API.** As respostas guardadas são julgadas de novo, e a decisão anterior continua no histórico.
- **Limitação das palavras-chave.** Os textos fictícios usam os mesmos modelos de frase o ano todo, e as palavras foram escritas por quem conhecia esses modelos. O acerto delas nos dados de teste tende a ser maior do que seria em uma empresa real.

## Revisão humana

- **Corrigir não é forçar.** O boleto corrigido só é aceito se passar pelas mesmas conferências da leitura. O que o sistema tinha lido fica guardado.
- **A conclusão não apaga a regra.** Na conciliação, a pessoa registra o que concluiu, e a situação dada pelas regras continua visível. Se a situação mudar, o caso volta para a fila.
- **Login por padrão.** Um middleware exige login em todas as telas, então uma tela nova já nasce protegida.

## Avaliação

- **Só o pacote `avaliacao` lê o gabarito.** Um teste impede que os módulos da aplicação importem esse pacote ou o gerador.
- **O relatório mede o sistema, não a pessoa.** Uma categoria corrigida na tela não melhora o acerto do modelo, e um boleto corrigido continua contando como revisão. A exceção é a conciliação, que já reflete a correção do boleto; nesse caso, o relatório avisa.
- **Erro sem aviso vem primeiro.** Um caso errado enviado para revisão custa tempo. Um caso errado tratado como certo pode passar despercebido.
- **A prova final rodou uma vez.** Prompt e limite foram congelados em um commit antes de enviar as contas de setembro a dezembro. O Gemini acertou 161 de 164, contra 133 das palavras-chave, e nenhuma das duas versões aprovou uma categoria errada. Os 3 erros dele são de descrições vagas e foram para revisão.
- **A prova final tem um limite.** Ela usa contas novas, mas não textos muito diferentes: os 40 fornecedores aparecem nos dois períodos, e 159 das 164 descrições seguem modelos de frase já vistos de janeiro a agosto.
- **O modelo foi comparado com uma solução simples.** Uma tabela que repete a categoria já usada para a mesma frase acertou 160 de 164, quase o mesmo que o Gemini. Então os 98,2% não provam que a IA era necessária. A tabela aprovou 3 categorias erradas, todas em descrições vagas vistas uma só vez no histórico; o Gemini mandou as três para revisão. A comparação foi feita depois da prova final, com a regra de aprovação definida antes de ver o resultado, e não mudou o sistema.

## Dependências entre os módulos

A conciliação usa os boletos, e corrigir um boleto precisa atualizar a conciliação. Para os dois módulos não dependerem um do outro, o de boletos envia um sinal do Django, e a conciliação responde a ele na mesma transação. Se a conciliação falhar, a correção é desfeita. As dependências permitidas estão em `tests/test_arquitetura.py`.
