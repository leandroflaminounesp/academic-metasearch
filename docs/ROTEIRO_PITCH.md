# Roteiro do Vídeo de Apresentação (cerca de 7 minutos e meio)

Roteiro para gravar o pitch do `academic-metasearch` (**Trilha de Pesquisa**) em linguagem simples, para quem nunca viu nem usou a ferramenta.

- **Como usar:** leia em voz alta os trechos **🎙️ Fala**; os trechos **🖥️ Na tela** dizem o que mostrar enquanto fala.
- **Tempo:** o texto falado tem cerca de 1.070 palavras, o que dá uns 7 minutos e meio em ritmo tranquilo (cerca de 145 palavras por minuto), dentro do limite de 4 a 8 minutos. Se no ensaio passar de 8 minutos, resuma os blocos 3 e 9 em uma frase cada (economiza cerca de 40 segundos).
- **Tom:** comece como uma propaganda (o problema e a ferramenta resolvendo) e só depois entre na parte técnica, sempre explicando cada termo com uma comparação do dia a dia.

---

## Antes de gravar

1. **Deixe uma pesquisa pronta.** Uma busca completa leva cerca de 12 minutos. Grave a execução à parte e acelere no vídeo, ou mostre o resultado de uma pesquisa já feita em `pesquisas/<nome>/`.
2. **Deixe abertos:**
   - terminal com o assistente (`academic-metasearch`), com a fonte grande;
   - VS Code com a árvore do projeto;
   - `docs/specs/project_spec.md`, `AGENTS.md` e as pastas `.github/skills/` e `.agents/skills/`;
   - a planilha `resultados_busca.xlsx` e o `auditoria_apis.log` de uma pesquisa;
   - a aba **Actions** do GitHub com o CI verde.
3. **Rode `pytest -v` uma vez antes** e deixe a tela final (`225 passed`) pronta para mostrar.

---

## Onde cada exigência da proposta aparece

| Exigência da proposta | Bloco do roteiro |
| :--- | :--- |
| Contexto e problema (o "por quê?") | 1 |
| O que a ferramenta faz, em linhas gerais e específicas | 2 |
| Como o código e o projeto estão organizados | 3 |
| Especificação (`docs/specs/project_spec.md`): objetivo, entradas, processamento, saídas, casos de erro e critérios de aceite | 4 |
| Harness (`AGENTS.md`, limites de escopo, proteção de dados) e skills criadas | 5 |
| Abordagem de IA (ferramenta vs. componente) | 6 |
| Qualidade, testes (`tests/`, `pytest`), `README.md`, `requirements.txt` e `manifest.yaml`; verificação do código gerado com IA | 7 |
| Ética e segurança (LGPD, transparência e limites da automação) | 8 |
| Dificuldades encontradas no desenvolvimento | 9 |
| Caso de uso e resultados | 10 |

---

## Roteiro

### Bloco 1 — O problema (0:00 – 0:35)

**🖥️ Na tela:** você falando; depois, várias abas do navegador abertas, cada uma com uma base diferente (OpenAlex, BDTD, PubMed...).

**🎙️ Fala:**
> Imagine que você vai começar uma revisão bibliográfica. Abre uma base, digita a busca, anota os resultados. Depois abre outra, e outra, e outra. Só que cada base entende a busca de um jeito: numa funciona, na outra dá erro, na outra volta zero. No fim, ficam várias planilhas cheias de artigos repetidos e nenhum registro do que deu errado.
>
> Esse é o dia a dia de quem pesquisa, aqui na Unesp e em qualquer universidade. Para resolver esse gargalo, eu criei o **academic-metasearch**, na Trilha de Pesquisa.

### Bloco 2 — A ferramenta em ação (0:35 – 1:30)

**🖥️ Na tela:** o assistente rodando no terminal: escolha do grupo de fontes, nome da pesquisa, Construtor Guiado, pré-visualização, barra de progresso e, no fim, a pasta da pesquisa com a planilha aberta.

**🎙️ Fala:**
> O academic-metasearch faz uma busca só em **18 fontes científicas ao mesmo tempo**, todas abertas e gratuitas, sem cadastro nem chave de acesso: bases internacionais, como OpenAlex e PubMed, e brasileiras, como a BDTD e os repositórios da Unesp e da Unicamp.
>
> Funciona como uma conversa no terminal. Eu escolho as fontes por área, dou um nome à pesquisa, que ganha uma pasta só dela, e o **Construtor Guiado** me ajuda a montar a busca em seis passos: palavras, aspas, exclusões e combinações, com uma revisão de ortografia que não estraga siglas como ETEC.
>
> Antes de disparar, vejo como cada base vai receber a busca. No final, recebo uma **planilha do Excel**, sem repetidos e ordenada por relevância, e um **relatório** do que aconteceu em cada base.

### Bloco 3 — Como o projeto está organizado (1:30 – 2:05)

**🖥️ Na tela:** VS Code com a árvore de pastas; passe o cursor por `src/metasearch/`, `connectors/`, `tests/` e `docs/`.

**🎙️ Fala:**
> Por dentro, o projeto é em Python e funciona como uma linha de montagem: uma parte conversa com você, outra adapta a busca ao "idioma" de cada base, cada base tem o seu conector, todos com as mesmas regras, um maestro dispara tudo em paralelo e, no fim, os artigos recebem nota, os repetidos saem e a planilha é salva. Ao redor ficam a documentação, os testes e a pasta de cada pesquisa. E o motor serve para qualquer área: o tema vem da pesquisa, não do código.

### Bloco 4 — A especificação (2:05 – 3:20)

**🖥️ Na tela:** `docs/specs/project_spec.md`, rolando pelas seções; ao falar dos erros, mostre o fim do `auditoria_apis.log` com a seção "Diagnóstico e como agir".

**🎙️ Fala:**
> Antes de programar, eu escrevi a **especificação**, o `project_spec.md`. Isso é o **Spec-Driven Development**: como a planta de uma casa, ela diz o que a ferramenta precisa fazer antes de o código existir.
>
> Ela define o **objetivo**; as **entradas**: o assistente, a linha de comando ou um arquivo de texto; o **processamento**: adaptar a busca, consultar em paralelo, dar nota e tirar duplicados por DOI e título; e as **saídas**: planilha de 10 colunas, CSV, relatório e um ponto de retomada.
>
> Ela prevê também os **casos de erro**, que viraram códigos de **E01 a E08**, como as luzes do painel de um carro. O portal bloqueou achando que era robô? É o E01: a base é pausada para não travar as outras. A base está lenta? É o E03: a ferramenta tenta de novo e segue. A busca voltou vazia? É o E08, com uma dica para afrouxar. Cada código sai no fim do relatório, dizendo o que fazer.
>
> E ela fecha com os **critérios de aceite**: nenhuma chave de acesso, todos os testes aprovados e documentação fiel ao código.

### Bloco 5 — Harness: AGENTS.md e skills (3:20 – 4:25)

**🖥️ Na tela:** `AGENTS.md`, seção por seção; depois as pastas `.github/skills/` e `.agents/skills/` abertas.

**🎙️ Fala:**
> No desenvolvimento, eu usei assistentes de IA. Para eles não saírem do trilho, criei o **harness**, como a rédea de um cavalo. O centro dele é o **AGENTS.md**, um regulamento que todo assistente segue dentro do projeto.
>
> Ele **limita o escopo**: só fontes abertas, gratuitas e sem chave, motor separado do tema e tudo alinhado à especificação. Ele **protege os dados**: nenhuma senha no código, mensagens de erro limpas, só dados bibliográficos públicos, como pede a LGPD, e respeito às bases, com intervalo entre as consultas. E exige **testes que rodam sem internet**.
>
> Junto com ele, criei **sete skills**, receitas prontas para tarefas que se repetem. Três de engenharia: adicionar um repositório, ligar um perfil temático sem mexer no motor e escrever testes com dados fictícios. Quatro de operação: cadastrar um conector, proteger contra bloqueios e diagnosticar erros, conferir se código e documentação batem, e orientar os modos de busca.

### Bloco 6 — Abordagem de IA (4:25 – 5:00)

**🖥️ Na tela:** `README.md`, seção "Abordagem de IA (Ferramenta vs. Componente)".

**🎙️ Fala:**
> A IA entrou como **ferramenta de desenvolvimento**: para planejar os módulos, escrever e reorganizar o código, gerar testes e diagnosticar falhas reais, sempre guiada pela especificação e pelo AGENTS.md.
>
> **Dentro da ferramenta não há IA generativa** nem modelo treinado; por isso não há base de treino, hiperparâmetros nem divisão em treino, validação e teste. A nota de relevância vem do **BM25**, uma fórmula estatística clássica de busca. A única ajuda externa de linguagem é a revisão ortográfica do LanguageTool, um serviço público que só sugere: quem decide é o pesquisador.

### Bloco 7 — Qualidade, testes e reprodutibilidade (5:00 – 5:45)

**🖥️ Na tela:** terminal com `pytest -v` terminando em `225 passed`; depois a aba Actions do GitHub verde; por fim `README.md`, `requirements.txt` e `manifest.yaml`.

**🎙️ Fala:**
> Para verificar o código gerado com IA, nada entra sem passar nos testes: são **225 testes automáticos** na pasta `tests`, rodando com `pytest` e dados fictícios, **sem acessar a internet**, como um simulador de voo. Todo conector passa pelo mesmo teste de regras. Quando reorganizei as partes maiores do código, comparei a versão antiga e a nova em **10 mil simulações de uso**, com respostas idênticas. E, a cada mudança, o GitHub roda os testes sozinho no Linux e no Windows.
>
> Para reproduzir, o `README.md` explica a instalação, as dependências estão no `requirements.txt` e o `manifest.yaml` resume a versão, as entradas, as saídas e as fontes.

### Bloco 8 — Ética e segurança (5:45 – 6:20)

**🖥️ Na tela:** `.gitignore` e `.env.example`; depois uma linha do `auditoria_apis.log` com o e-mail mascarado (`***@***`).

**🎙️ Fala:**
> A ferramenta só coleta **dados bibliográficos públicos**: título, resumo, autores, revista, ano e link. Pesquisas, resultados e configurações pessoais ficam fora do GitHub, o e-mail é opcional e sai **mascarado** no relatório, não há senha no código e os arquivos vindos das bases são lidos com proteção contra conteúdo malicioso.
>
> E eu sou transparente sobre os **limites**: a nota é uma triagem e não substitui a leitura, cada base entrega só a primeira página de resultados e a cobertura depende das próprias bases.

### Bloco 9 — Dificuldades encontradas (6:20 – 6:40)

**🖥️ Na tela:** `docs/GUIA_E_CASO_DE_USO.md`, tabela "Dificuldades reais encontradas".

**🎙️ Fala:**
> No caminho, houve dificuldades reais: portais que bloqueavam a busca achando que era um robô, uma API que saiu do ar, conexões lentas e um corretor que trocava a sigla ETEC por "etc.". Cada problema virou uma solução: detector de bloqueio, catálogo só com fontes testadas e proteção de siglas.

### Bloco 10 — Caso de uso e resultados (6:40 – 7:10)

**🖥️ Na tela:** a planilha `resultados_busca.xlsx` da pesquisa de exemplo e o resumo final do `auditoria_apis.log`.

**🎙️ Fala:**
> Para testar de verdade, fiz uma pesquisa sobre **inovação em defesa**: 9 bases e 52 buscas, 26 em português e 26 em inglês. Em menos de 12 minutos, chegaram **1.353 registros**. A ferramenta tirou **762 repetidos**, mais da metade, e entregou **591 trabalhos únicos**, ordenados por relevância. Uma das bases ficou lenta no começo, o relatório marcou E03, e ela se recuperou e entregou 310 registros.

### Fechamento (7:10 – 7:25)

**🖥️ Na tela:** a página do repositório no GitHub.

**🎙️ Fala:**
> Em resumo: uma busca, dezoito fontes abertas, resultado limpo e rastreável. O academic-metasearch transforma dias de trabalho repetitivo em minutos e deixa o pesquisador livre para o que importa: ler e analisar. Obrigado!

---

## Se perguntarem (glossário rápido)

| Termo | Em uma frase |
| :--- | :--- |
| **API** | Porta de entrada que uma base oferece para programas fazerem buscas automaticamente. |
| **OAI-PMH** | Padrão usado por repositórios universitários para compartilhar a lista de trabalhos publicados. |
| **AND / OR / NOT** | Operadores da busca: "e" (os dois termos), "ou" (qualquer um) e "não" (exclui o termo). |
| **BM25** | Fórmula clássica que dá nota a um texto conforme quantas vezes e onde aparecem as palavras buscadas. |
| **Deduplicação** | Retirada de registros repetidos, comparando DOI e título. |
| **Circuit Breaker** | "Disjuntor": pausa uma base que falha seguidamente para ela não atrasar as outras. |
| **Rate limit** | Intervalo mínimo entre consultas à mesma base, para não sobrecarregá-la. |
| **Spec-Driven Development** | Escrever primeiro a especificação (o que o sistema deve fazer) e depois programar seguindo ela. |
| **Harness** | Conjunto de regras e receitas (`AGENTS.md` e skills) que guia os assistentes de IA no projeto. |
| **Skill** | Receita pronta, passo a passo, para uma tarefa que se repete. |
| **pytest / dados sintéticos** | Ferramenta de testes automáticos; dados sintéticos são dados fictícios criados só para testar. |
| **CI (integração contínua)** | O GitHub roda os testes sozinho a cada mudança no projeto. |
| **LGPD** | Lei Geral de Proteção de Dados: aqui, só metadados públicos e nenhum dado pessoal sensível. |
