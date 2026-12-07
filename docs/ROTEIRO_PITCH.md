# Roteiro do Vídeo de Apresentação (cerca de 4 minutos e meio)

Roteiro objetivo do pitch do `academic-metasearch` (**Trilha de Pesquisa**), seguindo os componentes exigidos na proposta do projeto final. Leia os trechos **Fala**; **Tela** indica o que mostrar.

**Antes de gravar:** deixe abertos o `README.md`, a árvore do projeto, `docs/specs/project_spec.md`, `AGENTS.md`, as pastas `.github/skills/` e `.agents/skills/`, a saída de `pytest -v` e a planilha e o relatório de uma pesquisa já executada.

---

### 1. Contexto, problema e proposta (0:00 – 0:45)

**Tela:** `README.md`, início.

**Fala:**
> Este é o academic-metasearch, desenvolvido na Trilha de Pesquisa. Na revisão bibliográfica, o pesquisador precisa repetir a mesma busca em várias bases, cada uma com sintaxe e limites próprios, e depois juntar os resultados e remover duplicatas manualmente. Isso consome tempo e deixa pouco registro do processo.
>
> A proposta é uma ferramenta em Python que faz uma única busca em 18 fontes científicas abertas, gratuitas e sem chave de acesso: 14 bases, como OpenAlex, Crossref e BDTD, e 4 repositórios institucionais, como o da Unesp. Ela ajuda a montar a busca, adapta a consulta a cada base, remove duplicados e entrega uma planilha ordenada por relevância, com um relatório de cada consulta.

### 2. Organização do projeto (0:45 – 1:05)

**Tela:** árvore de pastas.

**Fala:**
> O código fica em `src/metasearch`, dividido em módulos: interface com o usuário, montagem e adaptação da busca, um conector por fonte, execução em paralelo, resiliência, pontuação e armazenamento. A documentação fica em `docs`, os testes em `tests`, e cada pesquisa gera sua própria pasta em `pesquisas`.

### 3. Especificação (1:05 – 2:00)

**Tela:** `docs/specs/project_spec.md`.

**Fala:**
> O desenvolvimento seguiu o Spec-Driven Development: a especificação, em `docs/specs/project_spec.md`, foi escrita antes do código. Ela define o objetivo; as entradas, que são o assistente interativo, a linha de comando ou um arquivo de texto; o processamento, com adaptação por base, consulta em paralelo, pontuação BM25 e deduplicação por DOI e título; e as saídas: planilha Excel e CSV com 10 colunas, relatório de auditoria e um ponto de retomada.
>
> Ela também define os casos de erro, codificados de E01 a E08, como bloqueio do portal, instabilidade de rede e busca sem resultados, que aparecem no relatório com a orientação de como agir. E define os critérios de aceite: nenhuma chave de API, todos os testes aprovados e documentação coerente com o código.

### 4. Harness: AGENTS.md e skills (2:00 – 2:45)

**Tela:** `AGENTS.md`; depois as pastas `.github/skills/` e `.agents/skills/`.

**Fala:**
> O harness reúne as instruções para os agentes de IA usados no desenvolvimento. O `AGENTS.md` limita o escopo: apenas fontes abertas, gratuitas e sem chave, núcleo genérico separado do tema da pesquisa e alinhamento com a especificação. E define as regras de proteção de dados: nenhum segredo no código, logs sanitizados, coleta restrita a metadados bibliográficos públicos, conforme a LGPD, e respeito ao limite de requisições de cada fonte.
>
> Criei sete skills, que são procedimentos para tarefas recorrentes. Três de engenharia: adicionar conectores, integrar perfis temáticos e escrever testes offline. Quatro operacionais: registrar conectores no catálogo, resiliência e diagnóstico de erros, verificação de coerência entre código e documentação, e modos de busca.

### 5. Abordagem de IA (2:45 – 3:10)

**Tela:** `README.md`, seção "Abordagem de IA".

**Fala:**
> A IA foi usada como ferramenta de desenvolvimento: no planejamento dos módulos, na geração e refatoração de código, na geração de testes e no diagnóstico de falhas. Ela não é componente da solução: não há modelo de linguagem nem treinamento, portanto não há base de treino, hiperparâmetros ou particionamento. A relevância é calculada pelo BM25, um algoritmo estatístico determinístico.

### 6. Qualidade, testes e reprodutibilidade (3:10 – 3:35)

**Tela:** `pytest -v` terminando em `228 passed`; depois `README.md`, `requirements.txt` e `manifest.yaml`.

**Fala:**
> Para validar o código gerado com IA, há 228 testes unitários em `tests`, executados com `pytest`, com dados sintéticos e sem acesso à internet. A cada alteração, eles rodam automaticamente no GitHub Actions. O `README.md` traz as instruções de instalação e uso, as dependências estão no `requirements.txt` e o `manifest.yaml` descreve versão, entradas, saídas e fontes.

### 7. Ética e segurança (3:35 – 4:05)

**Tela:** `.gitignore` e `.env.example`.

**Fala:**
> O repositório não contém dados sensíveis: só são coletados metadados bibliográficos públicos, as pesquisas e configurações locais ficam fora do Git, não há chaves no código e o e-mail opcional é mascarado nos logs. Quanto à transparência, o `README.md` documenta o uso de IA e os limites da automação: a pontuação apoia a triagem, mas não substitui a leitura do pesquisador, e a cobertura depende das fontes consultadas.

### 8. Caso de uso, resultados e dificuldades (4:05 – 4:35)

**Tela:** a planilha `resultados_busca.xlsx` e o resumo do `auditoria_apis.log`.

**Fala:**
> No caso de uso, uma pesquisa sobre inovação em defesa, com 9 bases e 52 consultas em português e inglês, levou cerca de 12 minutos e retornou 1.353 registros. Após a deduplicação, restaram 591 trabalhos únicos, uma redução de 56%. As principais dificuldades foram bloqueios anti-robô, APIs descontinuadas, instabilidade de rede e a correção ortográfica alterando siglas, tratadas com detecção de bloqueio, um catálogo de fontes verificadas e proteção de siglas. Obrigado.
