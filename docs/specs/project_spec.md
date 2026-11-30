# Especificação do Projeto — Motor Federado de Busca Acadêmica (`academic-metasearch`)

## 1. Objetivo
Fornecer uma ferramenta computacional genérica, modular e reprodutível para consulta simultânea (metabusca) em múltiplos indexadores e repositórios acadêmicos de acesso aberto, recebendo um conjunto externo de palavras-chave definidas pelo usuário em arquivo `.txt`, aplicando filtragem/ranqueamento sintático-semântico e exportando resultados deduplicados.

O núcleo do sistema é **agnóstico de tema**, mantendo um espaço arquitetural reservado (`DomainProfile`) para acoplamento futuro de prosopografias, ontologias ou regras específicas de domínio sem alterar o motor de coleta.

## 2. Entradas
1. **Arquivo de palavras-chave (`--keywords`, padrão `data/keywords.example.txt`):**
   - Arquivo texto UTF-8 com uma palavra-chave ou expressão booleana por linha.
   - Linhas vazias e comentários iniciados por `#` são ignorados.
   - Opcionalmente aceita prefixo de eixo temático no formato `EIXO | query`.
2. **Arquivo de endpoints OAI-PMH (`--oai-file`, opcional):**
   - Lista de repositórios acadêmicos (ex.: universidades brasileiras) no formato `CODIGO | URL_OAI`.
3. **Perfil de domínio (`--profile`, opcional / reservado):**
   - Interface reservada para carregar listas de autores (prosopografia), termos de bloqueio anti-ruído ou vocabulários controlados externos.
4. **Variáveis de ambiente (`.env`, opcionais):**
   - `ACADEMIC_EMAIL` (para *polite pool*), `OPENALEX_API_KEY` (opcional), `S2_API_KEY` (opcional).

## 3. Processamento
1. **Carregamento e validação:** leitura do `.txt` de entrada, sanitização e deduplicação de queries.
2. **Orquestração concorrente:** execução em pool de threads (`ThreadPoolExecutor`) respeitando *rate limit* individual por provedor.
3. **Resiliência:** *Circuit Breaker* por API (desativa temporariamente conectores após falhas fatais/transitórias consecutivas) e fallback controlado de SSL para repositórios nacionais.
4. **Pontuação e Filtragem (`scoring.py`):**
   - Modo padrão (ferramenta genérica): pontuação baseada em BM25 sobre os termos extraídos do `.txt` do usuário.
   - Modo estendido (espaço reservado `DomainProfile`): suporte a pesos de prosopografia/clusters externos e desambiguação em janela.
5. **Persistência incremental (Checkpoint):** gravação transacional em SQLite (`WAL mode`) evitando retrabalho em caso de interrupção.

## 4. Saídas
- `output/checkpoint_busca.db`: banco SQLite com queries concluídas e trabalhos deduplicados.
- `output/resultados_busca.csv`: tabela UTF-8 com BOM, ordenada por score de relevância.
- `output/resultados_busca.xlsx`: planilha Excel formatada (quando `openpyxl` disponível).
- `output/auditoria_apis.log`: log estruturado de status HTTP, tempo de resposta e contagem de registros (sem exposição de credenciais).

## 5. Casos de Erro e Tratamento
| Cenário de Erro | Comportamento Esperado |
| :--- | :--- |
| Arquivo `.txt` inexistente ou sem queries válidas | Encerra com mensagem clara (`FileNotFoundError` / `ValueError`) antes de abrir conexões HTTP. |
| Chaves opcionais ausentes no `.env` | Executa OpenAlex e Semantic Scholar em modo público gratuito (sem cabeçalhos vazios de autenticação). |
| Erro HTTP `401`/`403`/`429` ou bloqueio anti-bot HTML | Registra no log de auditoria e aciona *Circuit Breaker* após limite de falhas sem derrubar as demais bases. |
| Timeout ou erro de certificado SSL em repositório nacional | Aplica timeout curto e fallback SSL controlado mantendo a execução do pipeline. |
| Interrupção pelo usuário (`Ctrl+C`) | Preserva todos os registros já concluídos no SQLite para retomada futura. |

## 6. Critérios de Aceite
- Nenhum segredo (chave de API, token ou e-mail pessoal) presente no código-fonte versionado.
- Execução completa da suíte de testes unitários (`pytest`) offline usando dados sintéticos e *mocks* HTTP, com 100% de aprovação.
- Execução funcional via CLI lendo um arquivo `.txt` genérico de palavras-chave e gerando `.db` e `.csv`/`.xlsx`.
- Conectores restritos apenas a bases gratuitas/abertas (sem APIs pagas ou dependentes de acordo comercial fechado).
