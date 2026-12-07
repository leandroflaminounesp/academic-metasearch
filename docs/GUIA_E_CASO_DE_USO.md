# Guia Acessível do Projeto: Desafios Reais e Caso de Uso

Este guia apresenta, em linguagem direta e acessível, os desafios técnicos superados no desenvolvimento do `academic-metasearch` e os resultados de um levantamento real auditado.

---

## 1. Dificuldades Reais Encontradas (Do Técnico ao Dia a Dia)

| O que aconteceu na prática | Como o projeto resolveu nos bastidores | Onde está no código |
| :--- | :--- | :--- |
| **1. Portais bloqueando buscas ou fora do ar (WSL2):** em testes de campo, `SciELO` retornou bloqueio Cloudflare (403), `BrCris` apresentou API descontinuada (404) e `HAL` recusou conexão no WSL2, além de páginas devolverem HTML anti-bot com HTTP 200. | Foi implementado um detector de HTML anti-bot no Circuit Breaker e consolidado o catálogo padrão com as **14 bases REST + 4 repositórios OAI-PMH** confirmados em HTTP 200 (`UNESP`, `IPEA`, `UNICAMP`, `DIALNET`, etc.), preservando cobertura via `OpenAlex`, `Crossref`, `DOAJ`, `BDTD` e `Oasisbr`. | `resilience.py` (`registrar_resultado_api`), `connectors/__init__.py` |
| **2. Cada base aceita uma sintaxe diferente:** umas exigem texto simples, outras falham em URL longa ou devolvem XML, resumos invertidos por posição e caracteres invisíveis que corrompem o Excel. | Foi criado um **Adaptador por Indexador** com pré-visualização antes do disparo, conectores específicos por formato, reconstrução de resumos invertidos e sanitização para Excel. | `query_adapter.py`, `scoring.py` (`reconstruir_resumo_openalex`), `storage.py` (`_limpar_dataframe_excel`) |
| **3. Corretor alterando siglas e sugerindo maiúscula inicial:** o verificador tentava trocar `ETEC` por `etc.` e sugeria capitalizar termos minúsculos como `inteligencia` para `Inteligencia` (regra `UPPERCASE_SENTENCE_START`) em vez de acentuar. | Siglas em MAIÚSCULAS passaram a ser protegidas, `UPPERCASE_SENTENCE_START` foi desativada, trocas só de maiúscula/minúscula são ignoradas e a caixa original é preservada, priorizando acentuação e erros de digitação. | `translator.py` (`verificar_ortografia_termos`), `tests/test_query_builder_and_translator.py` |
| **4. Redes universitárias e arquivos do Windows:** portais como `Oasisbr` e `BDTD` apresentavam falhas em IPv6 ou lentidão, e arquivos `.txt` do Windows chegam em ANSI (`cp1252`). | O motor força IPv4 (`AF_INET`), usa timeout ampliado (30s) com fallback SSL e retentativa, lê UTF-8/`cp1252` e protege as correções iniciais (como um caractere residual em `interactive.py` e ajustes em `config.py`) com testes de regressão. | `resilience.py` (`requisicao_resiliente`), `loaders.py` (`_ler_texto_seguro`), `tests/test_audit_fixes.py` |
| **5. Coerência após auditoria e higiene para GitHub:** revisão cruzada alinhou o catálogo (`18` fontes), conectou falhas aos códigos `E01–E08`, separou a navegação regressiva com limpeza de checkpoints, preservou cores ANSI em quebras de linha, adicionou `.gitignore` e sincronizou a documentação com a suíte de testes offline. | Código, `.gitignore`, `manifest.yaml`, `README.md`, `project_spec.md`, `DESCRITORES_MODELO.txt` e testes foram unificados em uma mesma versão. | `interactive.py`, `query_builder.py`, `pipeline.py`, `docs/specs/project_spec.md` |

---

## 2. Caso de Uso Real Executado e Auditado (`inovação_em_defesa`)

Levantamento real executado com o bloco `[1] geral` (9 indexadores: `openalex`, `crossref`, `doaj`, `openaire`, `zenodo`, `dataverse`, `la_referencia`, `bdtd`, `oasisbr`) utilizando **52 consultas** (26 combinações em Português + 26 paralelas em Inglês).

### Resultados Consolidados (`auditoria_apis.log`)

- **Tempo total de execução:** `11m56s`
- **Total bruto aprovado nas APIs:** **1.353 registros**
  - `OpenAlex`: 479 | `Crossref`: 390 | `OpenAIRE`: 310 | `Oasisbr`: 64 | `BDTD`: 37 | `DOAJ`: 33 | `Zenodo`: 23 | `LA Referencia`: 17 | `Dataverse`: 0
- **Total único exportado (`resultados_busca.xlsx`):** **591 registros únicos** (762 duplicatas eliminadas automaticamente — redução de **56,3%**)
- **Diagnóstico de erro em produção (`E03`):** o `OpenAIRE` sofreu 2 timeouts iniciais (`40s`), não atingiu o limite do Circuit Breaker, recuperou-se nas consultas seguintes entregando 310 registros e gerou ao final do log a orientação `[E03 - INSTABILIDADE DE REDE/TIMEOUT]`.

### Amostra Real da Planilha (`resultados_busca.xlsx`)

| Score | Fonte | Ano | Título (amostra) | Eixo (`Query_Origem`) |
| :---: | :--- | :---: | :--- | :--- |
| `0.9981` | `07.OPENAIRE` | 2025 | Strategic Innovation in Economic Development and Defense Industries | `inovação_em_defesa_11_EN` |
| `0.7362` | `22.BDTD_IBICT` | 2017 | Base industrial de defesa e arranjos institucionais: África do Sul, Austrália e Brasil... (UFRGS) | `inovação_em_defesa_08_PT` |
| `0.6746` | `18.LA_REFERENCIA` | 2024 | O regime especial de tributação para a indústria de defesa (RETID)... (FGV) | `inovação_em_defesa_08_PT` |
| `0.6528` | `21.OASISBR_IBICT` | 2018 | A padronização como política e estratégia propulsora... (ESG) | `inovação_em_defesa_08_PT` |

### Análise Crítica e Limites Observados na Prática

1. **Deduplicação por título vs. DOI (resolvido na v1.4.0):** na execução de referência (`v1.3.0`), as linhas 2 e 3 compartilhavam o mesmo DOI (`10.4018/979-8-3373-1687-1.ch007`), mas uma veio sem subtítulo (OpenAIRE) e outra com subtítulo (OpenAlex). A partir da `v1.4.0`, `storage.py` passou a aplicar deduplicação híbrida por DOI normalizado, título sem subtítulo e similaridade no mesmo ano.
2. **Triagem vs. curadoria humana:** os registros no topo (scores positivos com `KW:...`) apresentam alta aderência temática; já os registros com score `0.0` (`Match_Indexador`) misturam itens relevantes sem resumo disponível na API com ruídos externos, motivando a evolução futura de ranqueamento ponderado por campo (Título > Resumo) e auditoria automática pós-entrega.

---

## 3. Limitações Atuais Conhecidas e Evoluções Reservadas

1. **Paginação REST limitada à primeira página (15–25 itens por busca):** ideal para levantamento exploratório rápido sem sobrecarregar APIs gratuitas; paginação configurável por profundidade fica prevista para evolução futura.
2. **Coleta OAI-PMH em lote único (`OAI_PMH_BATCH`):** lê atualmente o primeiro bloco XML sem seguir `resumptionToken` e aplica apenas termos `NOT` comuns entre consultas; suporte paginado com recorte temporal (`from=`) e avaliação individual por consulta compõem o roadmap futuro.
3. **Ranqueamento BM25 puramente lexical:** não diferencia peso entre Título e Resumo nem realiza leitura vetorial/semântica; ponderação por campo, cobertura de blocos `AND` e auditoria pós-entrega ficam mapeadas como evolução.
4. **Filtros Estruturados Multidimensionais:** além de janela de anos (`1/3/5/10` anos ou intervalo), evoluir para facetas combinadas por tipo de documento, idioma, acesso aberto com PDF (`Unpaywall`), área temática, país/instituição e contagem mínima de citações.
5. **Catálogo OAI-PMH em massa e Assistente de Prosopografia em Espiral:** suporte futuro para listagens universitárias por esfera/UF e fluxo guiado em 5 fases (semente temática -> núcleo duro por citação -> enriquecimento via ORCID/XML Lattes/projetos -> taxonomia e clusters -> varredura exaustiva alimentando `DomainProfile`).
