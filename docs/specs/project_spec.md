# Especificação do Projeto — Motor Federado de Busca Acadêmica (`academic-metasearch`)

## 1. Objetivo
Fornecer uma estação computacional modular e reprodutível para consulta simultânea (metabusca) em 23 fontes acadêmicas 100% gratuitas e sem chave de API (17 APIs REST + 6 repositórios OAI-PMH), oferecendo Construtor Booleano Guiado no terminal, revisão ortográfica/tradução opcional, adaptação personalizada por indexador, filtragem local e exportação deduplicada.

## 2. Entradas
1. **Assistente Interativo (`python main.py`):**
   - Verificação inicial de conexão (`ONLINE`/`OFFLINE`).
   - Seleção combinatória e numérica unificada de grupos, subgrupos, bases individuais ou repositórios OAI-PMH.
   - Criação de espaço isolado por pesquisa em `pesquisas/<nome>/<nome>.txt` (sem alterar `DESCRITORES_MODELO.txt`).
   - Construtor Guiado (7 etapas reversíveis com controle de aspas, exclusões `NOT`, combinações livres ou esgotamento automático, correção ortográfica protegendo siglas e tradução pública paralela para Inglês) ou Modo Avançado via `.txt`.
   - Pré-visualização com edição/exclusão de temas e ajuste fino por indexador.
2. **Execução direta via CLI (`main.py --keywords ...`):**
   - Arquivo `.txt` UTF-8 (fallback `cp1252`) com formato `EIXO | query`, `--bloco`, `--apis`, `--oai-file`, `--no-oai`, `--profile`, `--output-dir`, `--min-score`.
3. **Variável de ambiente (`.env`, opcional):**
   - `ACADEMIC_EMAIL` (para identificação *Polite Pool* nas APIs abertas).

## 3. Processamento e Resiliência
1. **Adaptação por indexador (`query_adapter.py`):** ajusta cada query para o limite de caracteres e dialeto de cada base mantendo o filtro completo localmente.
2. **Orquestração concorrente (`pipeline.py`):** execução paralela com *rate limit* individual, *Circuit Breaker* e detecção de bloqueios anti-bot HTML.
3. **Pontuação e filtragem (`scoring.py`):** BM25 com normalização de acentos e enforcement local de exclusões `NOT`.
4. **Persistência (`storage.py`):** SQLite (`WAL mode`) com deduplicação insensível a acentos e exportação limpa sempre iniciada do zero por pesquisa.

## 4. Saídas (em `pesquisas/<nome>/`)
- `<nome>.txt`: descritores aprovados na pesquisa.
- `resultados_busca.xlsx` e `resultados_busca.csv`: tabela ordenada com **10 colunas**:
  `ID_Registro`, `Fonte_API`, `Tokens_Capturados`, `Score_Confianca`, `Titulo`, `Autores`, `Veiculo_Repositorio`, `Ano`, `URL`, `Query_Origem`.
- `auditoria_apis.log`: relatório técnico alinhado com status HTTP, tempo e totais consolidados.
- `checkpoint_busca.db`: base SQLite local da execução.

## 5. Critérios de Aceite
- Zero chaves de API hardcoded ou exigidas.
- 100% da suíte `pytest` aprovada offline via *mocks*.
- Workspace limpo sem artefatos temporários no controle de versão.
