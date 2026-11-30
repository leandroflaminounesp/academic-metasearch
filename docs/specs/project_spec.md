# Especificação do Projeto — Motor Federado de Busca Acadêmica (`academic-metasearch`)

## 1. Objetivo
Fornecer uma ferramenta computacional genérica, modular e reprodutível para consulta simultânea (metabusca) em múltiplos indexadores e repositórios acadêmicos 100% gratuitos e sem chave obrigatória, recebendo um conjunto externo de palavras-chave definidas pelo usuário em arquivo `.txt`, aplicando ranqueamento BM25 e exportando resultados deduplicados.

O núcleo do sistema é **agnóstico de tema**, mantendo um espaço arquitetural reservado (`DomainProfile`) para acoplamento futuro de perfis temáticos externos sem alterar o motor de coleta.

## 2. Entradas
1. **Arquivo de palavras-chave (`--keywords`, padrão `COMECAR_AQUI_BUSCA.txt`):**
   - Arquivo texto UTF-8 (com fallback `cp1252`) com uma palavra-chave ou expressão booleana por linha.
   - Linhas vazias e comentários iniciados por `#` são ignorados.
   - Opcionalmente aceita prefixo de eixo temático no formato `EIXO | query`.
2. **Seleção de bloco (`--bloco`, padrão `geral`) ou APIs (`--apis`):**
   - `geral` (padrão): `openalex`, `crossref`, `doaj`, `openaire`, `oasisbr`, `bdtd`, `la_referencia`.
   - Blocos opcionais gratuitos por área/necessidade: `saude` (`europe_pmc`), `educacao` (`eric`), `preprints` (`arxiv`, `hal`), `dados` (`datacite`), `brasil` (`scielo`), `extras`, `todos`.
3. **Arquivo de endpoints OAI-PMH (`--oai-file`, opcional):**
   - Lista de repositórios acadêmicos multidisciplinares no formato `CODIGO | URL_OAI` (desativável via `--no-oai`).
4. **Perfil de domínio (`--profile`, opcional / reservado):**
   - Interface reservada para carregar listas de autores, termos de bloqueio anti-ruído ou vocabulários controlados externos.
5. **Variáveis de ambiente (`.env`, opcionais):**
   - `ACADEMIC_EMAIL` (para *polite pool*), `OPENALEX_API_KEY` (opcional), `S2_API_KEY` (opcional).

## 3. Processamento
1. **Carregamento e validação:** leitura do `.txt` de entrada, sanitização e deduplicação de queries.
2. **Orquestração concorrente:** execução em pool de threads (`ThreadPoolExecutor`) respeitando *rate limit* individual por provedor.
3. **Resiliência:** *Circuit Breaker* por API, *exponential backoff* em `429`, pré-verificação `?verb=Identify` em OAI-PMH e fallback controlado de SSL para repositórios nacionais.
4. **Pontuação e Filtragem (`scoring.py`):** pontuação baseada em BM25 sobre os termos positivos do `.txt` do usuário (ignorando termos após `NOT`).
5. **Persistência incremental (Checkpoint):** gravação transacional em SQLite (`WAL mode`), atualizando duplicatas quando um novo registro obtém maior `Score_Confianca`.

## 4. Saídas
- `output/checkpoint_busca.db`: banco SQLite com queries concluídas e trabalhos deduplicados.
- `output/resultados_busca.csv` e `output/resultados_busca.xlsx`: tabela ordenada por relevância com **10 colunas**:
  `ID_Registro`, `Fonte_API`, `Tokens_Capturados`, `Score_Confianca`, `Titulo`, `Autores`, `Veiculo_Repositorio`, `Ano`, `URL`, `Query_Origem`.
- `output/auditoria_apis.log`: log estruturado de status HTTP, tempo de resposta e contagem de registros (sem exposição de credenciais).

## 5. Casos de Erro e Tratamento
| Cenário de Erro | Comportamento Esperado |
| :--- | :--- |
| Arquivo `.txt` inexistente ou sem queries válidas | Encerra com mensagem clara (`FileNotFoundError` / `ValueError`) antes de abrir conexões HTTP. |
| Chaves opcionais ausentes no `.env` | Executa em modo 100% público gratuito (sem cabeçalhos vazios de autenticação). |
| Erro HTTP `401`/`403`/`429` ou bloqueio anti-bot HTML | Registra no log de auditoria e aciona *Circuit Breaker* após limite de falhas sem derrubar as demais bases. |
| Timeout ou erro de certificado SSL em repositório nacional | Aplica timeout controlado e fallback SSL mantendo a execução do pipeline. |
| Interrupção pelo usuário (`Ctrl+C`) | Preserva todos os registros já concluídos no SQLite para retomada futura. |

## 6. Critérios de Aceite
- Nenhum segredo presente no código-fonte versionado.
- Execução completa da suíte de testes unitários (`pytest`) offline usando dados sintéticos e *mocks* HTTP, com 100% de aprovação.
- Execução funcional via CLI lendo um arquivo `.txt` genérico e gerando `.db`, `.csv` e `.xlsx` com as 10 colunas especificadas.
- Conectores restritos exclusivamente a bases abertas, gratuitas e sem chave obrigatória.
