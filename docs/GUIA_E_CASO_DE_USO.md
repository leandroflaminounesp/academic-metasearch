# Guia Acessível do Projeto: Desafios Reais, Estratégia e Caso de Uso

Este guia traduz as soluções técnicas do `academic-metasearch` para uma linguagem direta e acessível (ideal para pesquisadores de qualquer área e para a apresentação em vídeo de 4 a 8 minutos).

---

## 1. Dificuldades Reais Encontradas (Do Técnico ao Dia a Dia)

| O que aconteceu na prática (visão simples) | Como o projeto resolveu nos bastidores | Onde isso está provado no código |
| :--- | :--- | :--- |
| **1. Portais bloqueando ou fora do ar em testes reais no WSL2:** em verificação prática, `SciELO` retornou bloqueio Cloudflare (403), `BrCris` retornou API descontinuada (404) e `HAL` recusou conexão no WSL2, enquanto algumas páginas devolviam HTML anti-bot com HTTP 200. | Criamos detector automático de HTML anti-bot dentro do *Circuit Breaker* e consolidamos no fluxo padrão as **14 bases REST + 4 repositórios OAI-PMH** confirmados em HTTP 200 (UNESP, IPEA, UNICAMP, DIALNET, etc.), mantendo cobertura equivalente via OpenAlex/Crossref/DOAJ/BDTD/Oasisbr. | `resilience.py` (`registrar_resultado_api`), `connectors/__init__.py` |
| **2. Cada base "fala uma língua" diferente:** umas só aceitam texto simples, outras quebram em URL longa, outras devolvem XML ou resumos fragmentados por posição e caracteres invisíveis que corrompem o Excel. | Criamos um **Adaptador por Indexador** com pré-visualização antes do disparo, conectores específicos por formato, reconstrução de resumos invertidos e sanitização para Excel. | `query_adapter.py`, `scoring.py` (`reconstruir_resumo_openalex`), `storage.py` (`_limpar_dataframe_excel`) |
| **3. Corretor tentando "consertar" siglas brasileiras:** ao revisar acentos em português, o verificador sugeria trocar a sigla `ETEC` por `etc.`. | Protegemos palavras em letras MAIÚSCULAS contra correções automáticas e mantivemos revisão/edição manual linha a linha para o pesquisador. | `translator.py` (`verificar_ortografia_termos`), `tests/test_query_builder_and_translator.py` |
| **4. Redes universitárias no WSL2 e acentos no Windows:** portais como `Oasisbr` e `BDTD` falhavam ou davam timeout em IPv6/rede lenta, além de arquivos `.txt` salvos no padrão ANSI (`cp1252`) do Windows e falhas de sintaxe detectadas na depuração inicial (como um caractere `z` solto e quebra em `config.py`). | O motor força IPv4 (`AF_INET`), usa timeout ampliado (30s) com fallback SSL e retentativa, lê UTF-8/`cp1252` e toda correção virou teste de regressão offline. | `resilience.py` (`requisicao_resiliente`), `loaders.py` (`_ler_texto_seguro`), `tests/test_audit_fixes.py` |
| **5. Auditoria e alinhamento contínuo:** revisão técnica identificou divergências entre documentação antiga (23 fontes) e catálogo ativo atual (18 fontes), além da necessidade de aplicar `NOT` comuns também no lote OAI-PMH e conectar erros do log à Spec (`E01–E08`). | Alinhamos código, `manifest.yaml`, `README.md`, `project_spec.md`, `resilience.py` e adicionamos testes de regressão offline. | `pipeline.py`, `resilience.py`, `docs/specs/project_spec.md`, `tests/test_bug_fixes.py` |

---

## 2. Caso de Uso Real Executado e Auditado (`inovação_em_defesa`)

Levantamento real executado com o bloco **`[1] geral`** (9 indexadores: `openalex`, `crossref`, `doaj`, `openaire`, `zenodo`, `dataverse`, `la_referencia`, `bdtd`, `oasisbr`) utilizando **52 consultas** (26 combinações em Português + 26 paralelas em Inglês):

### Resultados Consolidados (`auditoria_apis.log`)
- **Tempo total de execução:** `11m56s`
- **Total bruto aprovado nas APIs:** **1.353 registros**
  - `OpenAlex`: 479 | `Crossref`: 390 | `OpenAIRE`: 310 | `Oasisbr`: 64 | `BDTD`: 37 | `DOAJ`: 33 | `Zenodo`: 23 | `LA Referencia`: 17 | `Dataverse`: 0
- **Total único exportado (`resultados_busca.xlsx`):** **591 registros únicos** (**762 duplicatas eliminadas automaticamente — 56,3% de redução**)
- **Diagnóstico de erro em produção (`E03`):** o `OpenAIRE` sofreu 2 timeouts iniciais (`40s`), não atingiu o limite do *Circuit Breaker*, recuperou-se nas consultas seguintes entregando 310 registros e gerou ao final do log a orientação `[E03 - INSTABILIDADE DE REDE/TIMEOUT]`.

### Amostra Real da Planilha (`resultados_busca.xlsx`)
| Score | Fonte | Ano | Título (amostra) | Eixo (`Query_Origem`) |
| :---: | :--- | :---: | :--- | :--- |
| `0.9981` | `07.OPENAIRE` | 2025 | *Strategic Innovation in Economic Development and Defense Industries* | `inovação_em_defesa_11_EN` |
| `0.7362` | `22.BDTD_IBICT` | 2017 | *Base industrial de defesa e arranjos institucionais: África do Sul, Austrália e Brasil...* (UFRGS) | `inovação_em_defesa_08_PT` |
| `0.6746` | `18.LA_REFERENCIA` | 2024 | *O regime especial de tributação para a indústria de defesa (RETID)...* (FGV) | `inovação_em_defesa_08_PT` |
| `0.6528` | `21.OASISBR_IBICT` | 2018 | *A padronização como política e estratégia propulsora...* (ESG) | `inovação_em_defesa_08_PT` |

### Análise Crítica e Limites Observados na Prática
1. **Deduplicação por título vs. DOI:** as linhas 2 e 3 da planilha compartilham o mesmo DOI (`10.4018/979-8-3373-1687-1.ch007`), mas uma veio sem subtítulo (OpenAIRE) e outra com subtítulo (OpenAlex) — demonstrando oportunidade futura de deduplicação também por DOI.
2. **Triagem vs. curadoria humana:** os registros no topo (scores positivos com `KW:...`) apresentam forte aderência temática; já os registros com score `0.0` (`Match_Indexador`, linhas 383–592) misturam itens relevantes sem resumo disponível na API com eventuais ruídos externos, reforçando que a automação apoia a triagem sem substituir a leitura crítica do pesquisador.
