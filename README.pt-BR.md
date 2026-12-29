# Hands-on | Orquestração de fluxos de IA generativa com Amazon Bedrock e AWS Step Functions

[English](README.md) · **Português (Brasil)**

Quando uma aplicação usa um modelo para analisar um documento, a primeira resposta útil costuma chegar rápido. A parte mais interessante vem depois. Se faltar o preço, vale pedir uma nova versão? E se um serviço estiver indisponível, até quando a aplicação deve insistir antes de chamar alguém da equipe?

No **InsightFlow AI**, você vai analisar a mesma proposta com um único prompt de redação, com especialistas em sequência e com três análises em paralelo. Depois, vamos provocar uma omissão no relatório e uma falha em uma dependência. No fim, você conseguirá seguir o pedido desde a resposta HTTP até o estado que aceitou o relatório ou solicitou revisão humana.

**Intermediário · 45–60 min · us-east-1 · Laboratório independente · AIP-C01 Skill 2.5.5**

## Caso de uso

A Northwind Retail está comparando fornecedores de backup. A Atlas Supply oferece retenção de 35 dias por US$ 2.400 mensais. A meta de recuperação em oito horas parece ótima. Mas, ao ler a [proposta](samples/atlas.txt), você percebe que o prazo não é garantido e que não há crédito por descumprimento. Trocar “meta” por “garantia” mudaria o que a equipe acredita estar contratando.

Compras precisa de um parecer curto sobre os aspectos técnicos, financeiros e de risco. Mantivemos o relatório em inglês para facilitar a comparação com o documento original. Mesmo com o parecer aceito, a decisão de compra continua com a equipe. Nenhuma etapa assina contratos ou envia mensagens ao fornecedor.

## Arquitetura de orquestração e fluxo da proposta

![Fluxo do InsightFlow AI desde o cliente autenticado até o registro da decisão](architecture/flow-pt.png)

[SVG editável](architecture/flow-pt.svg) · [Python](code/worker.py) · [Amazon States Language](code/flow.py)

<details><summary>Mermaid</summary>

```mermaid
flowchart LR
   C[CloudShell] --> G[API Gateway] --> S[Submit Lambda]
   S --> B[(S3)]
   S --> F[Step Functions Standard]
   F --> A[Analyst Lambda]
   A <--> B
   A --> M[Bedrock Converse]
   A --> D[(DynamoDB)]
   A --> L[CloudWatch Logs]
```

</details>

1. **Envio.** O cliente Python no AWS CloudShell assina `POST /jobs` com credenciais temporárias. O API Gateway verifica a autorização pelo IAM. O código 202 confirma o recebimento. Ainda não sabemos se o relatório será aceito.
2. **Início.** O API Gateway chama a função Lambda Submit, que confere o modo e o tamanho da entrada e cria um ID para o pedido.
3. **Armazenamento.** A Submit grava a proposta em um bucket privado do S3 usando o ID como prefixo. No teste de arquivo grande, ela acrescenta linhas em branco depois que recebe a requisição.
4. **Orquestração.** A Submit inicia um fluxo Standard com a chave do objeto, o modo, o tamanho em bytes, o ID e o contador de revisões. O histórico permanece disponível para investigar o caminho percorrido.
5. **Distribuição.** O Step Functions chama a Analyst com uma operação específica em cada tarefa. Map repete uma operação para vários itens. Parallel atribui trabalhos diferentes a ramos fixos. Choice escolhe o próximo caminho.
6. **Leitura e gravação.** A Analyst divide o documento no S3, extrai as linhas identificadas por assunto e grava cada versão com uma chave própria. Apenas trechos curtos e referências circulam entre os estados.
7. **Inferência.** A Analyst usa a API Converse do Bedrock com o Amazon Nova Micro para produzir análises, sintetizar o relatório e avaliá-lo em outra chamada. O mesmo modelo assume papéis diferentes e pode repetir o erro cometido na redação.
8. **Rastreabilidade.** O DynamoDB registra o consumo por pedido e etapa, além da decisão final. O CloudWatch Logs recebe tempos e quantidades de tokens. O cliente combina esses dados com o histórico e as versões salvas no S3.

## Pré-requisitos

- [ ] Entre em uma [conta AWS de laboratório](https://console.aws.amazon.com/), selecione **US East (N. Virginia)** e confira o acesso ao [Nova Micro](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-micro.html) em us-east-1. Use apenas dados fictícios. Confira as cotas do Bedrock para três chamadas simultâneas.
- [ ] Use uma função com acesso ao CloudShell e permissão para criar e excluir os recursos de [stack.py](code/stack.py) pelo CloudFormation, criar e repassar as três funções IAM, invocar a API e consultar logs, objetos, tabela e histórico. A limpeza exige permissão para esvaziar o bucket. O primeiro uso do API Gateway pode exigir a criação de uma função vinculada ao serviço. Preserve as funções compartilhadas.
- [ ] Abra o [CloudShell](https://us-east-1.console.aws.amazon.com/cloudshell/home?region=us-east-1) na barra do console. Escolha o ambiente padrão com acesso à internet e aguarde o terminal. Git, Python 3, Boto3 e AWS CLI já estão disponíveis. Guarde a pasta até o fim da limpeza. Você não precisa instalar nada no computador, criar chaves ou ter feito outro laboratório.

**Estimativa de custo · dezembro de 2026, us-east-1.** Reserve de US$ 0 a US$ 1 para uma rodada curta com os exemplos e limpeza imediata. A estimativa não representa uma fatura nem impõe um limite. Consulte os preços do [Bedrock](https://aws.amazon.com/bedrock/pricing/) e das [transições Standard](https://aws.amazon.com/step-functions/pricing/). API, Lambda, armazenamento, DynamoDB e logs também podem gerar cobranças. Dados armazenados podem continuar gerando custos até a exclusão.

## Hands-on

### 1. Confira a proposta e execute os testes

#### Conhecendo a estrutura do projeto

📂 **bedrock-insightflow-lab/**<br>
├─ 📄 [`samples/atlas.txt`](samples/atlas.txt) — proposta de exemplo<br>
├─ 📄 [`code/flow.py`](code/flow.py) — define o fluxo<br>
└─ 📄 [`code/worker.py`](code/worker.py) — executa a análise

☁️ **O que será criado** · `lab.py deploy` — O API Gateway recebe propostas. O Step Functions coordena as funções Lambda, o S3 guarda documentos e o DynamoDB registra o andamento.

```bash
git --version
python3 -V
aws --version
git clone https://github.com/higorbarbosa/bedrock-insightflow-lab.git insightflow
cd insightflow
ls -1
```

Confira se a listagem inclui `samples`. Se faltar, confira a pasta com `pwd` antes de continuar.

```bash
cat samples/atlas.txt
python3 -m unittest discover tests
```

Espere quatro testes aprovados. Abra [worker.py](code/worker.py) e procure `checks` e `passed`. A primeira função procura três padrões numéricos específicos desta proposta. A segunda aceita PASS isolado, inclusive com algumas variações de pontuação ou negrito em Markdown. Nenhuma das duas comprova que as condições estão corretas.

**Por que testar a formatação?** Na primeira execução, o avaliador colocou PASS em negrito. Nosso código interpretou o resultado como reprovação e gastou as duas revisões. Corrigimos a leitura, incluímos testes de regressão e repetimos a comparação. As próximas duas telas documentam aquela primeira execução, fora dos oito resultados finais.

![Um PASS em negrito levou um relatório válido à revisão manual na implementação inicial.](images/verdict.png)

*Um PASS em negrito levou um relatório válido à revisão manual na implementação inicial.*

![A primeira versão preservou a meta de recuperação e a ressalva de que não havia garantia.](images/draft.png)

*A primeira versão preservou a meta de recuperação e a ressalva de que não havia garantia.*

### 2. Implante a infraestrutura e confira o acesso

Antes de começar, confira o [lab.py](lab.py). Ele monta o template do CloudFormation em memória e grava o ID da stack no arquivo local `run.json`. Mantenha esse arquivo fora do Git. Você pode examinar o template antes de implantar.

```bash
python3 -c 'from lab import build,json; print(json.dumps(build(),indent=2))'
python3 lab.py deploy
python3 lab.py status
python3 evidence.py resources
python3 evidence.py route
```

Aguarde **CREATE_COMPLETE**. Em CloudFormation → Stacks, abra o nome exibido e compare **Resources** com a primeira tela. Atualizamos as duas funções durante a correção da validação. Por isso, você pode ver CREATE_COMPLETE onde aparece UPDATE_COMPLETE.

![O CloudFormation gerencia 15 recursos, incluindo os dois grupos de logs.](images/resources.png)

*O CloudFormation gerencia 15 recursos, incluindo os dois grupos de logs.*

![AWS_IAM protege POST /jobs. A Analyst usa 256 MB e tempo limite de 55 segundos.](images/route.png)

*AWS_IAM protege POST /jobs. A Analyst usa 256 MB e tempo limite de 55 segundos.*

Abra API Gateway → APIs → sua API → Routes → POST /jobs. Mantenha **AWS_IAM**. Com NONE, chamadas sem assinatura poderiam iniciar processamento pago. A função Submit pode iniciar este fluxo. Entre as funções do laboratório, só a Analyst pode invocar o modelo especificado.

### 3. Leia o fluxo antes da execução

```bash
python3 evidence.py flow
python3 evidence.py policy
python3 evidence.py retry
```

Em [flow.py](code/flow.py), acompanhe **Plan**. O modo single vai direto para Compose. O serial executa Technical, Financial e Risk em ordem. O caminho padrão inicia três tarefas independentes em Parallel. Compose recebe as análises e os fatos extraídos. Evaluate lê o relatório e as evidências em outra chamada.

![Os tipos de estado implantados mostram onde a execução pode se dividir ou voltar.](images/workflow.png)

*Os tipos de estado implantados mostram onde a execução pode se dividir ou voltar.*

![Check verifica primeiro se houve aprovação. Se a terceira versão falhar, o fluxo segue para Manual review.](images/policy.png)

*Check verifica primeiro se houve aprovação. Se a terceira versão falhar, o fluxo segue para Manual review.*

![Duas retentativas permitem três tentativas no total. Parallel captura a falha de um ramo.](images/retry-policy.png)

*Duas retentativas permitem três tentativas no total. Parallel captura a falha de um ramo.*

**Revisão e retentativa resolvem problemas diferentes.** Revise envia o parecer para um novo prompt de redação sem repetir os especialistas. Retry repete a tarefa que falhou após dois e quatro segundos. Catch encaminha a falha persistente para uma pessoa. O fallback não usa outro modelo nem mantém um circuit breaker compartilhado.

### 4. Compare três formas de analisar a mesma proposta

```bash
python3 lab.py single serial parallel
python3 evidence.py single
python3 evidence.py serial
python3 evidence.py parallel
```

Cada modo inicia um pedido. Copie o ID após **HTTP 202**. O cliente consulta o andamento até a conclusão e grava um arquivo por modo. Repetir o mesmo modo substitui o arquivo local e cria uma nova execução na nuvem.

![Um prompt de redação e uma avaliação explicam as duas chamadas registradas.](images/single.png)

*Um prompt de redação e uma avaliação explicam as duas chamadas registradas.*

![Cada especialista começa quando o anterior termina.](images/serial.png)

*Cada especialista começa quando o anterior termina.*

![Compare os tempos de entrada das três análises. Todas começaram aos 691 ms nesta execução.](images/parallel.png)

*Compare os tempos de entrada das três análises. Todas começaram aos 691 ms nesta execução.*

Abra Step Functions → State machines → nome exibido por status → **Executions**. Localize o ID e abra **Table view** e **State view**. A linha do tempo distingue tarefas simultâneas de tarefas em sequência. As capturas incluem a execução de desenvolvimento e os próximos experimentos.

![Associe o nome da execução ao ID retornado pelo cliente.](images/executions.png)

*Associe o nome da execução ao ID retornado pelo cliente.*

![Na execução repair, os três especialistas começaram juntos antes da primeira versão.](images/timeline.png)

*Na execução repair, os três especialistas começaram juntos antes da primeira versão.*

### 5. Provoque uma revisão e depois esgote o limite

```bash
python3 lab.py repair reject
python3 evidence.py repair
python3 evidence.py reject
```

Em repair, o código substitui a primeira resposta do modelo por “Technical: Daily backups only.” A inferência ocorreu e gerou consumo. As verificações identificam três fatos ausentes e um prompt separado pede ao modelo que explique as lacunas. Abra **Graph view** e selecione **Execution input and output** para ver o contador final.

![Siga o caminho verde de Check até Compose passando por Revise.](images/graph.png)

*Siga o caminho verde de Check até Compose passando por Revise.*

![A segunda versão passou. Só a redação e a avaliação se repetiram.](images/repair.png)

*A segunda versão passou. Só a redação e a avaliação se repetiram.*

![O valor 1 em attempt indica uma revisão após a versão original.](images/corrected.png)

*O valor 1 em attempt indica uma revisão após a versão original.*

Em reject, o código insere o texto incompleto em todas as versões. Observe os horários. Três especialistas, três redações e três avaliações explicam as nove respostas. A máquina de estados termina mesmo que o avaliador continue pedindo correções.

![O contador para em duas revisões. A decisão final é manual.](images/reject.png)

*O contador para em duas revisões. A decisão final é manual.*

### 6. Diferencie falha transitória de falha persistente

```bash
python3 lab.py retry fallback
python3 evidence.py fallback
python3 evidence.py jobs
```

Em retry, o ramo Risk grava um marcador no S3 e lança TemporaryFailure antes da primeira chamada ao modelo. Na segunda tentativa, encontra o marcador e prossegue. Em fallback, as três tentativas falham antes da inferência. Os outros dois especialistas ainda podem gerar consumo. Abra a execução fallback e compare o ramo que falhou com a saída final.

![O intervalo entre falhas inclui as esperas de dois e quatro segundos.](images/fallback.png)

*O intervalo entre falhas inclui as esperas de dois e quatro segundos.*

![A análise de risco falhou. Os outros dois especialistas concluíram o trabalho.](images/caught.png)

*A análise de risco falhou. Os outros dois especialistas concluíram o trabalho.*

![A saída indica manual e explica a indisponibilidade de uma dependência.](images/manual.png)

*A saída indica manual e explica a indisponibilidade de uma dependência.*

![SUCCEEDED indica que o fluxo tratou a exceção. Confira a decisão antes de liberar o relatório.](images/jobs.png)

*SUCCEEDED indica que o fluxo tratou a exceção. Confira a decisão antes de liberar o relatório.*

### 7. Ultrapasse o limite de 256 KiB

```bash
python3 lab.py limit
python3 lab.py large
python3 evidence.py large
python3 evidence.py objects
```

O primeiro comando tenta iniciar uma execução com 270.000 caracteres ASCII de preenchimento dentro do JSON. Espere um erro de validação. A [cota do Step Functions](https://docs.aws.amazon.com/step-functions/latest/dg/service-quotas.html) é de 262.144 bytes em UTF-8 para a entrada ou saída de execução, tarefa e estado. Usar uma referência só resolve se os resultados intermediários também forem pequenos.

![A entrada direta falhou na validação. O pedido com o documento maior no S3 terminou normalmente.](images/limit.png)

*A entrada direta falhou na validação. O pedido com o documento maior no S3 terminou normalmente.*

O modo large amplia o exemplo de 340 para 276.821 bytes no S3. Map lê três partes com MaxConcurrency igual a 3. O extrator descarta linhas em branco e mantém fatos curtos identificados por assunto. O preenchimento testa o transporte dos dados. Não mede a compreensão de um contrato longo. Para documentos reais, preserve registros inteiros nas divisões e mantenha referências às páginas.

![As três ocorrências de Extract aparecem antes das análises.](images/large.png)

*As três ocorrências de Extract aparecem antes das análises.*

![O S3 contém a origem, as partes e um objeto por versão. Compare repair e reject.](images/objects.png)

*O S3 contém a origem, as partes e um objeto por versão. Compare repair e reject.*

### 8. Confira as evidências

```bash
python3 evidence.py ledger
python3 lab.py logs
python3 lab.py summary
```

Em DynamoDB → Explore items, selecione a tabela Results indicada por status. Consulte **job** com o ID de repair. A chave de ordenação **stage** distingue especialistas, versões, avaliações e o item Decision. Em CloudWatch → Log groups, abra o grupo da Analyst e procure o mesmo ID. Aguarde alguns instantes se os logs ainda estiverem chegando.

![Cada resposta registrada traz tokens de entrada, tokens de saída e duração em milissegundos.](images/ledger.png)

*Cada resposta registrada traz tokens de entrada, tokens de saída e duração em milissegundos.*

![Os últimos dez eventos do CloudWatch podem incluir vários pedidos. Confira o ID antes de comparar os valores.](images/logs.png)

*Os últimos dez eventos do CloudWatch podem incluir vários pedidos. Confira o ID antes de comparar os valores.*

![O cliente mantém um JSON local por modo. Estas são as oito execuções que preservamos.](images/results.png)

*O cliente mantém um JSON local por modo. Estas são as oito execuções que preservamos.*

| Modo | Decisão | Fluxo em ms | Chamadas | Tokens de entrada | Tokens de saída |
|---|---|---:|---:|---:|---:|
| single | accepted | 4574 | 2 | 282 | 83 |
| serial | accepted | 4622 | 5 | 613 | 156 |
| parallel | accepted | 5327 | 5 | 607 | 150 |
| repair | accepted | 4793 | 7 | 858 | 244 |
| reject | manual | 6610 | 9 | 1039 | 337 |
| retry | accepted | 5940 | 5 | 607 | 150 |
| fallback | manual | 7942 | 2 | 174 | 47 |
| large | accepted | 4142 | 5 | 607 | 150 |

**O que chamou atenção.** A execução paralela levou 705 ms a mais que a sequencial. Os três ramos começaram aos 691 ms, mas a síntese só iniciou aos 3.138 ms. O ramo mais lento e o tempo de orquestração influenciam o total. Uma amostra por modo é insuficiente para concluir qual é mais rápido. Repita com o mesmo modelo e os mesmos documentos, alterne a ordem e salve cada resultado antes de repetir.

Os três caminhos normais preservaram a meta e a ausência de garantia. Nos oito pedidos, registramos **4.787 tokens de entrada e 1.317 de saída**. Para estimar o custo de inferência, multiplique cada quantidade pela tarifa correspondente e some os dois valores. A investigação inicial acrescentou 887 tokens de entrada e 289 de saída. As contagens cobrem respostas registradas e podem deixar de fora retentativas cobradas. A duração do fluxo exclui envio e consultas do cliente.

### 9. Explore os relatórios no InsightFlow AI

```bash
python3 dashboard.py
```

No CloudShell, selecione **Actions → Download file**. Cole o caminho completo exibido e clique em Download. Abra **insightflow.html** no computador. O painel salvo não chama a AWS. Para explorar [nossas execuções](samples/runs.json) sem implantar nada, clone o repositório em um computador com Python 3.10 ou superior e execute `python3 dashboard.py --sample`. As duas opções escrevem no mesmo arquivo. Renomeie seu relatório antes de gerar outro.

![Compare decisão, duração e tokens antes de abrir um pedido.](images/panel-compare.png)

*Compare decisão, duração e tokens antes de abrir um pedido.*

![Single mostra o relatório e a chamada separada de avaliação.](images/panel-one.png)

*Single mostra o relatório e a chamada separada de avaliação.*

Abra **serial** e **parallel**. Leia a análise de risco antes de comparar velocidade. Um resumo mais rápido que transforme uma meta em promessa contratual seria reprovado pela equipe de compras.

![Serial só começa a próxima análise quando a anterior termina.](images/panel-sequence.png)

*Serial só começa a próxima análise quando a anterior termina.*

![Parallel mostra as chamadas mais demoradas desta amostra. A tabela de etapas está em ordem de chave. Veja a cronologia abaixo dela.](images/panel-concurrent.png)

*Parallel mostra as chamadas mais demoradas desta amostra. A tabela de etapas está em ordem de chave. Veja a cronologia abaixo dela.*

Selecione **repair → Earlier draft 1**. Leia as duas versões e abra **reject** para encontrar os termos ausentes no parecer. Você aceitaria um relatório com os três números certos e as unidades trocadas? Experimente esse caso em um teste antes de confiar em uma validação numérica.

![A primeira versão omitiu as análises financeira e de risco. A revisão recuperou as duas.](images/panel-revised.png)

*A primeira versão omitiu as análises financeira e de risco. A revisão recuperou as duas.*

![O avaliador ainda aponta informações ausentes após duas revisões.](images/panel-rejected.png)

*O avaliador ainda aponta informações ausentes após duas revisões.*

![Retry recuperou a execução sem revisar o texto. A tentativa que falhou não chegou ao Bedrock.](images/panel-recovered.png)

*Retry recuperou a execução sem revisar o texto. A tentativa que falhou não chegou ao Bedrock.*

![Fallback não tem relatório para baixar. As duas chamadas concluídas ainda aparecem.](images/panel-unavailable.png)

*Fallback não tem relatório para baixar. As duas chamadas concluídas ainda aparecem.*

![Selecione large → Download report. Confira o ID e a cláusula de recuperação em report.txt.](images/panel-document.png)

*Selecione large → Download report. Confira o ID e a cláusula de recuperação em report.txt.*

**Modo ao vivo opcional.** Para implantar localmente em vez de usar o CloudShell, instale Python 3 e Boto3 em um ambiente virtual e entre com a [AWS CLI v2 e o IAM Identity Center](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html). Use o mesmo perfil e a mesma pasta para implantar, abrir o servidor e limpar. O servidor local assina as requisições fora do navegador. Use apenas em sua máquina. Esse caminho opcional usa o mesmo backend. O teste na AWS foi feito pelo CloudShell com o HTML exportado.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install boto3
aws configure sso --profile insightflow
export AWS_PROFILE=insightflow
aws sso login
python3 lab.py deploy
python3 dashboard.py --serve
```

Abra http://127.0.0.1:8777 e envie **samples/atlas.txt**. Escolha um modo e clique em Run analysis. Cada envio pode gerar cobrança. Use apenas texto fictício UTF-8 com menos de 12.000 bytes, os três marcadores originais e os mesmos termos numéricos. O exemplo não interpreta PDFs. Aguarde a conclusão e encerre o servidor com Ctrl+C antes da limpeza.

### 10. Remova os recursos

```bash
python3 lab.py cleanup
```

Salve o relatório antes. Na pasta da implantação, a limpeza confere ID, nome e tag da stack, verifica execuções ativas, esvazia o bucket do lab e exclui a stack. Nunca coloque outros arquivos nesse bucket. Abra CloudFormation → Stacks, filtre por **Deleted** e procure o nome original. Confira a lista de recursos. Ao terminar, apague os resultados locais e o clone descartável.

![Confirmamos DELETE_COMPLETE na stack e nos 15 recursos gerenciados.](images/cleanup.png)

*Confirmamos DELETE_COMPLETE na stack e nos 15 recursos gerenciados.*

## O que mudaria com agentes?

Neste fluxo, quem desenvolve escolhe as tarefas, a ordem e o limite de repetições. O modelo produz texto dentro desse plano. Um agente com [Strands](https://strandsagents.com/) seria útil se o analista precisasse escolher ferramentas dinamicamente, por exemplo para buscar um certificado ausente. O [Agent Squad](https://github.com/awslabs/agent-squad) pode encaminhar uma conversa a agentes especializados. Nenhum dos dois foi implantado aqui. Mantenha limites de gastos e autorização de compra fora das decisões do modelo.

## Solução de problemas

- **403** — Confira a função, as credenciais temporárias e a permissão execute-api:Invoke. Uma rota nova pode levar alguns segundos para propagar. Procure uma execução existente antes de enviar de novo.
- **Decisão manual inesperada** — Abra o evento da tarefa no Step Functions. Confira o acesso ao modelo, as cotas e o grupo de logs da Analyst. Uma falha tratada pode terminar em SUCCEEDED. Um parecer com formato desconhecido também impede a aprovação automática.
- **Limpeza interrompida** — Confira a stack. Se estiver ativa, aguarde os pedidos e repita a limpeza. Se perder o run.json, identifique a stack pela tag e pelo nome, esvazie apenas o bucket Docs correspondente e exclua essa stack pelo CloudFormation.

## Dicas para o exame · AIP-C01

- **Map ou Parallel?** Map atende uma quantidade variável de partes com a mesma lógica. Parallel reúne um conjunto conhecido de análises diferentes.
- **Retry ou Choice?** [Retry e Catch](https://docs.aws.amazon.com/step-functions/latest/dg/concepts-error-handling.html) tratam erros de execução. Choice pode recusar uma resposta tecnicamente bem-sucedida que omitiu um campo obrigatório.
- **Payload grande?** Passe a chave do S3 e limite o resultado de cada transformação, inclusive a saída agregada de Map.

## Resumo

A Atlas ofereceu uma meta de recuperação. Cabe à equipe decidir se ela basta. A evidência mais útil do laboratório é o caminho entre a cláusula original, o relatório, a revisão e a decisão registrada. Comece com um prompt e acrescente uma etapa quando souber qual falha ela evita e como medir seu efeito.
