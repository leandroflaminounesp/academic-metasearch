# Especificação Técnica — Motor Federado de Busca Acadêmica (`academic-metasearch`)

> **Trilha de Atuação:** Trilha de Pesquisa | **Versão:** `1.5.0` | **Arquitetura:** Spec-Driven Development

---

## 1. Objetivo

Fornecer uma estação computacional modular e reprodutível para consulta simultânea (metabusca) em **18 fontes acadêmicas ativas 100% gratuitas e sem chave de API** (14 APIs REST + 4 repositórios OAI-PMH, além de 3 conectores legados opcionais via CLI: `scielo`, `brcris`, `hal`), oferecendo Construtor Booleano Guiado no terminal, revisão ortográfica (PT-BR), adaptação personalizada por indexador, filtragem local e exportação deduplicada.

---

## 2. Entradas

1. **Assistente Interativo (`academic-metasearch` ou `python main.py`, sem argumentos):**
   - Verificação inicial de conexão (`ONLINE` / `OFFLINE`) e confirmações `[Sim (s) / Não (n)]` obrigatórias na linha abaixo (rejeitando Enter em branco), com feedback `↳ [Sim]` / `↳ [Não]`.
   - Navegação regressiva em bloco separado (abaixo do quadro da etapa e acima do campo de escolha, preservando cores ANSI na quebra de linhas), oferecendo retorno imediato (`v`) — inclusive para `1.2b` quando utilizada — e saltos (`v0..v4`) com limpeza seletiva de checkpoints posteriores.
   - Seleção combinatória e numérica unificada de grupos, subgrupos, bases individuais ou repositórios OAI-PMH (`1.1`, `1.2a`, `1.2b`).
   - Criação de espaço isolado por pesquisa em `pesquisas/<nome>/<nome>.txt` (sem alterar `DESCRITORES_MODELO.txt`) e etapa opcional de e-mail institucional com aviso colorido ao seguir `EM BRANCO`.
   - Construtor Booleano Guiado (`Passos 1..7`) com Enter fluido + confirmação nos Passos 3/4/5/7, cálculo explícito de combinações, revisão PT-BR sem falsa capitalização (`UPPERCASE_SENTENCE_START` desativada) e proteção de siglas, ou Modo Avançado via `.txt`.
   - Pré-visualização (`4.2`) exibindo 100% das consultas e adaptações com motivos diretos antes das ações finais `[1..3]`, aceitando Enter como aprovar/iniciar (sempre com resumo e confirmação final antes do disparo).

2. **Execução direta via CLI (`academic-metasearch --keywords ...` ou `python main.py --keywords ...`):**
   - Arquivo `.txt` UTF-8 (fallback `cp1252`) com formato `EIXO | query`.
   - Parâmetros opcionais: `--bloco`, `--apis`, `--oai-file`, `--no-oai`, `--profile`, `--output-dir`, `--min-score`, `--retomar`, `--interativo` (abre o assistente) e `--gerar-txt <arquivo>` (gera um modelo de descritores e encerra).

3. **Variáveis de ambiente (`.env`, opcional):**
   - `ACADEMIC_EMAIL` (identificação cortês *Polite Pool* nas APIs abertas; sempre mascarado no log), `MAX_WORKERS_PARALELOS` (inteiro >= 1; valor inválido volta ao padrão `8`) e `PERMITIR_FALLBACK_TLS` (`1` padrão / `0` bloqueia requisições a hosts com certificado inválido).

---

## 3. Processamento e Resiliência

1. **Adaptação por indexador (`query_adapter.py`):** ajusta cada query para o limite de caracteres e dialeto de cada base mantendo o filtro `NOT` completo localmente.
2. **Orquestração concorrente (`pipeline.py`):** execução paralela com *rate limit* individual, *Circuit Breaker*, detecção de bloqueios anti-bot HTML e barra de progresso em 2 linhas no terminal (Linha 1: `%`, base, `Tempo est. query` e `Tempo est. total`; Linha 2: `Salvos na query`, `Total único salvo` e `Bases ativas`).
3. **Pontuação e filtragem (`scoring.py`):** BM25 lexical determinístico com normalização de acentos e enforcement local de exclusões `NOT` (além de aplicação de `NOT` comuns ao lote OAI-PMH).
4. **Persistência (`storage.py`):** SQLite (`WAL mode`) com deduplicação híbrida em 3 camadas (DOI normalizado; título idêntico; mesmo trabalho com e sem subtítulo ou similaridade >= 0.92 no mesmo ano, desde que DOI e autoria não se contradigam — títulos com o mesmo título principal e subtítulos diferentes não são fundidos). O registro de maior score é mantido como unidade coerente e só tem lacunas preenchidas (autoria, URL, ano, subtítulo); grafias absorvidas ficam na tabela auxiliar `variantes_titulo` e exportação limpa sempre iniciada do zero por pesquisa (salvo `--retomar`).

---

## 4. Saídas (em `pesquisas/<nome>/`)

- `<nome>.txt`: descritores aprovados na pesquisa.
- `resultados_busca.xlsx` e `resultados_busca.csv`: tabela consolidada com **10 colunas** (`ID_Registro`, `Fonte_API`, `Tokens_Capturados`, `Score_Confianca`, `Titulo`, `Autores`, `Veiculo_Repositorio`, `Ano`, `URL`, `Query_Origem`), gerada sempre que houver ao menos 1 registro aprovado.
- `auditoria_apis.log`: relatório técnico alinhado por query, resumo final e seção `3) DIAGNOSTICO E COMO AGIR` dialogando com os códigos `E01–E08` desta especificação.
- `checkpoint_busca.db`: base SQLite local para retomada segura.

---

## 5. Casos de Erro, Limites e Diagnóstico via Auditoria

### 5.1. Erros de Entrada e Pré-Execução

| Situação | Comportamento Esperado |
| :--- | :--- |
| **Sem internet (`OFFLINE`)** | Verificação inicial exibe `[OFFLINE]` e permite tentar reconectar (`r`), continuar mesmo assim (`s`) ou sair (`n` -> código `0`). |
| **Arquivo `.txt` ausente, vazio ou ANSI Windows** | Fallback automático para `cp1252`; se ausente ou vazio, lança `FileNotFoundError` / `ValueError` claro sem iniciar coleta. |
| **Tentativa de sobrescrever `DESCRITORES_MODELO.txt` ou nome reservado** | Bloqueio explícito em `loaders.py` protegendo o modelo raiz contra perda acidental. |
| **Enter em branco / resposta inválida em confirmações ou menus** | Menus e confirmações `[Sim/Não]` bloqueiam entrada vazia com quadro de erro vermelho; exceções fluídas documentadas (Passos 3, 4, 5, 7 e Etapa 4.2, além de e-mail opcional) sempre exigem confirmação `[Sim/Não]` explícita antes de prosseguir. |
| **LanguageTool indisponível ou sugestões indevidas** | Desativa `UPPERCASE_SENTENCE_START`, protege siglas e filtra trocas só de maiúscula/minúscula; se o serviço não responder, o Passo 6 segue sem sugestões, mantendo os termos como digitados. |

### 5.2. Erros de Execução e Rede (taxonomia `E01–E08` registrada no `auditoria_apis.log`)

| Código | Padrão no `auditoria_apis.log` | Reação Automática do Motor | Como o Pesquisador Deve Agir |
| :--- | :--- | :--- | :--- |
| `E01` | `HTTP 401/403` ou HTML anti-bot (`Anubis` / `Cloudflare` / `Next.js`) | Converte HTML anti-bot em `403` lógico; após 3 ocorrências (6 pontos), Circuit Breaker pausa a API na sessão. | Apoiar-se nas fontes redundantes ativas (`OpenAlex`, `Crossref`, `DOAJ`, `BDTD`, `Oasisbr`). |
| `E02` | `HTTP 429` (excesso de requisições) | Registra `AVISO/ERRO` sanitizado e pontua no Circuit Breaker. | Aguardar alguns minutos ou elevar o `delay` da base em `config.py`. |
| `E03` | HTTP `5xx`, exceções de rede (`ReadTimeout`, `ConnectionError`, `SSLError`) identificadas pelo tipo no campo `INFO` | A CLI força IPv4 (`AF_INET`), aplica 1 retentativa após `1.2s` e, se permitido por `PERMITIR_FALLBACK_TLS`, repete sem verificação TLS registrando o host no log (`TLS SEM VERIFICACAO`); segue para as demais fontes. | Reexecutar com `--retomar` ou repetir apenas a base afetada. |
| `E04` | `HTTP 400/414/422` (URL longa / sintaxe) | `query_adapter.py` previne na origem; se ocorrer, registra no log com query truncada. | Ajustar a expressão apenas para esse indexador na Pré-Visualização (opção `[3]`). |
| `E05` | `HTTP 404` (rota alterada na origem) | Loga ocorrência e acelera Circuit Breaker. | Usar fonte alternativa do mesmo grupo temático. |
| `E06` | `OAI_PMH:Identify` falhou | Aborta `ListRecords` imediatamente para evitar travamento da coleta. | Verificar disponibilidade do endpoint ou desmarcá-lo na seleção. |
| `E07` | Falha de parsing XML/JSON inesperado, ou XML recusado pelo `defusedxml` (`EntitiesForbidden` / `ExternalReferenceForbidden`: entidades expansivas ou referências externas) | Isola exceção por *thread*, sanitiza tokens/credenciais e prossegue com as demais bases. | Inspecionar campo `INFO` do registro no `auditoria_apis.log`. |
| `E08` | `HTTP 200` com `OK: 00` / Total `0` registros | Não grava CSV/XLSX vazios e exibe dica inteligente no terminal e no log. | Reduzir quantidade de termos ligados com `AND`, revisar `NOT` ou usar lista em Inglês. |

> **Nota sobre OAI-PMH multi-query:** como repositórios OAI-PMH rodam em lote único (`OAI_PMH_BATCH`), apenas termos `NOT` comuns a todas as queries do lote são aplicados automaticamente nessa etapa.

---

## 6. Critérios de Aceite

- Zero chaves de API hardcoded ou exigidas.
- 100% da suíte `pytest` aprovada offline via mocks e dados sintéticos.
- Consistência entre código, `README.md`, `manifest.yaml` e `project_spec.md` (`18` fontes ativas + `3` legadas).
- Suíte offline `pytest -v` 100% aprovada (`228` testes), com acesso à rede bloqueado durante os testes (`tests/conftest.py`).
- Todo conector de busca cumpre o contrato comum de `connectors/base.py` (Circuit Breaker, rate limit, `User-Agent` e isolamento de falhas), verificado para todas as fontes do catálogo em `tests/test_contrato_conectores.py`.
- XML vindo de fontes externas é sempre lido com `defusedxml` (nunca com `xml.etree` direto).
- Integração contínua (`.github/workflows/ci.yml`) aprovada: `pytest` em Linux (Python 3.11–3.13) e Windows, `ruff check .` e `mypy`.
- Workspace limpo protegido por `.gitignore` (sem `.venv/`, `.env`, `pesquisas/`, `output/` ou artefatos temporários no controle de versão).
